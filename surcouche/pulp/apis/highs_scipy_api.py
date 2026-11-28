# Ajout pulp-pyodide à PuLP 3.3.2 (licence MIT ; https://github.com/rohanfosse/pulp-pyodide).
"""
HiGHS_SCIPY : le solveur de PuLP quand CBC n'existe pas.

POURQUOI CE MODULE EXISTE. Pyodide exécute Python dans le navigateur. PuLP y
modélise très bien, mais il résout en lançant un programme externe, CBC,
binaire natif livré dans pulp/solverdir : un navigateur ne lance aucun
programme. Cette roue retire donc ces binaires (36 Mo), et ce module confie la
résolution à HiGHS, le solveur que scipy embarque déjà dans Pyodide, par
scipy.optimize.linprog (programme linéaire) et scipy.optimize.milp (variables
entières). Le code reste du vrai PuLP : LpProblem, LpVariable, lpSum,
prob += ..., prob.solve(), LpStatus, value, varValue, constraint.pi,
constraint.slack.

COMMENT LE MODÈLE EST TRADUIT. Une colonne par variable de lp.variables(), une
ligne par contrainte. PuLP range toute contrainte sous la forme
« expression + constante (sens) 0 » : le second membre vaut donc -constante.
HiGHS minimise ; une maximisation se résout en minimisant l'opposé, et les
résultats sont remis dans le sens du problème.

CONVENTIONS, VÉRIFIÉES CONTRE CBC (PuLP 3.3.2 complet, sept problèmes en
maximisation et minimisation, contraintes <=, >= et =, bornes, variable libre,
deux en nombres entiers, plus une relaxation : statut, objectif, valeurs, pi,
slack et dj identiques) :
  - pi : ce que gagne l'objectif optimal, dans son propre sens, quand le second
    membre augmente d'une unité. Positif pour une ressource saturée d'une
    maximisation, positif pour une demande saturée d'une minimisation.
  - slack : second membre moins valeur de l'expression, quel que soit le sens.
    Positif pour une contrainte <= non saturée, NÉGATIF pour une contrainte >=
    non saturée (c'est ce que rend CBC), nul pour une contrainte saturée.
  - dj (coût réduit) : ce que gagne l'objectif, dans son sens, quand la
    variable augmente d'une unité depuis sa valeur.
  - Problème en nombres entiers : pi et dj sont ceux du programme linéaire
    obtenu en fixant les variables entières à leur valeur optimale, comme le
    fait CBC. Ils ne disent pas ce que vaut une unité de plus en nombres
    entiers : pour des prix duaux, résoudre la relaxation (mip=False).
  - Pas de solution (impossible, non borné, limite de temps sans solution) :
    varValue, pi, slack et dj valent None. CBC y laisse des nombres sans
    signification.
  - -0.0 devient 0.0, une valeur à 1e-9 près d'un entier devient cet entier, et
    une variable entière est arrondie : x.varValue s'affiche 3.0, pas
    2.9999999999999996.

CE QUI DIFFÈRE DE CBC. Quand plusieurs solutions sont optimales, HiGHS peut en
rendre une autre que CBC. Aucun journal n'est affiché, même avec msg=True :
celui de HiGHS s'écrirait hors de la sortie du programme. gapAbs, threads,
cuts, strong, warmStart et les autres réglages propres à CBC sont acceptés et
ignorés.
"""

import sys

from .. import constants as const
from .core import LpSolver, PulpSolverError

# Au-delà, une valeur est un entier que le calcul en flottants a effleuré.
_PRES_D_UN_ENTIER = 1e-9


def _propre(valeur):
    """Un flottant lisible : -0.0 devient 0.0, 2.9999999999999996 devient 3.0."""
    if valeur is None:
        return None
    valeur = float(valeur)
    entier = round(valeur)
    if abs(valeur - entier) <= _PRES_D_UN_ENTIER * max(1.0, abs(valeur)):
        valeur = float(entier)
    return valeur + 0.0


class HiGHS_SCIPY(LpSolver):
    """HiGHS par scipy.optimize : linprog pour un PL, milp pour un PLNE.

    :param bool mip: False résout la relaxation continue, même avec des
        variables entières
    :param bool msg: accepté pour la compatibilité, aucun journal n'est affiché
    :param float timeLimit: limite de temps en secondes
    :param float gapRel: écart relatif toléré entre la solution entière et la
        borne (0.05 accepte une solution à 5 % de l'optimum)
    :param bool presolve: False désactive la présolution de HiGHS
    :param int maxNodes: nombre maximal de nœuds de l'arbre de recherche
    """

    name = "HiGHS_SCIPY"

    def __init__(
        self,
        mip=True,
        msg=False,
        timeLimit=None,
        gapRel=None,
        gapAbs=None,
        presolve=None,
        maxNodes=None,
        options=None,
        **ignores,
    ):
        LpSolver.__init__(
            self,
            mip=mip,
            msg=msg,
            options=options,
            timeLimit=timeLimit,
            gapRel=gapRel,
            gapAbs=gapAbs,
            presolve=presolve,
            maxNodes=maxNodes,
        )

    def available(self):
        try:
            import scipy.optimize  # noqa: F401
        except ImportError:
            return False
        return True

    def copy(self):
        # La copie de LpSolver perd timeLimit et les réglages : on les garde.
        return self.__class__(
            mip=self.mip,
            msg=self.msg,
            timeLimit=self.timeLimit,
            options=self.options,
            **self.optionsDict,
        )

    def actualSolve(self, lp, **kwargs):
        try:
            import numpy as np
            from scipy import sparse
            from scipy.optimize import Bounds, LinearConstraint, linprog, milp
        except ImportError:
            raise PulpSolverError(
                "HiGHS_SCIPY : scipy est nécessaire pour résoudre (import scipy a échoué)."
            ) from None
        if lp.sos1 or lp.sos2:
            raise PulpSolverError(
                "HiGHS_SCIPY : les contraintes SOS ne sont pas prises en charge."
            )
        lp.checkDuplicateVars()

        variables = list(lp.variables())
        contraintes = list(lp._constraints.values())
        n, m = len(variables), len(contraintes)
        rang = {id(v): j for j, v in enumerate(variables)}
        # HiGHS minimise : une maximisation devient la minimisation de l'opposé.
        signe = -1.0 if lp.sense == const.LpMaximize else 1.0

        c = np.zeros(n)
        if lp.objective is not None:
            for v, a in lp.objective.items():
                c[rang[id(v)]] += signe * float(a)

        lignes, colonnes, coefs = [], [], []
        bas = np.full(m, -np.inf)
        haut = np.full(m, np.inf)
        for i, k in enumerate(contraintes):
            for v, a in k.items():
                lignes.append(i)
                colonnes.append(rang[id(v)])
                coefs.append(float(a))
            second_membre = -float(k.constant)
            if k.sense in (const.LpConstraintGE, const.LpConstraintEQ):
                bas[i] = second_membre
            if k.sense in (const.LpConstraintLE, const.LpConstraintEQ):
                haut[i] = second_membre
        A = sparse.csr_matrix((coefs, (lignes, colonnes)), shape=(m, n))

        lb = np.array([-np.inf if v.lowBound is None else float(v.lowBound) for v in variables])
        ub = np.array([np.inf if v.upBound is None else float(v.upBound) for v in variables])
        entiers = np.zeros(n, dtype=bool)
        for j, v in enumerate(variables):
            if v.cat == const.LpBinary:
                lb[j], ub[j] = max(lb[j], 0.0), min(ub[j], 1.0)
            if self.mip and v.cat in (const.LpInteger, const.LpBinary):
                entiers[j] = True

        options = {}
        if self.timeLimit is not None:
            options["time_limit"] = float(self.timeLimit)
        if self.optionsDict.get("presolve") is not None:
            options["presolve"] = bool(self.optionsDict["presolve"])

        def sans_doute(resoudre):
            """Résout, et lève le doute « impossible ou non borné ». La
            présolution de HiGHS s'arrête parfois sur ce constat (statut 4 de
            scipy) sans trancher, par exemple pour max w, w >= 1, w entier, que
            CBC dit non borné. Sans présolution, HiGHS tranche."""
            r = resoudre(options)
            if r.status == 4 and options.get("presolve", True):
                r = resoudre(dict(options, presolve=False))
            return r

        def programme_lineaire(lb_pl, ub_pl):
            """Le PL sous la forme de linprog : <= et =, les >= retournés.
            Rend (statut scipy, x, pi par contrainte, dj par variable)."""
            le = np.flatnonzero(np.isfinite(haut) & ~np.isfinite(bas))
            ge = np.flatnonzero(np.isfinite(bas) & ~np.isfinite(haut))
            eq = np.flatnonzero(np.isfinite(bas) & np.isfinite(haut))
            A_ub = sparse.vstack([A[le], -A[ge]], format="csr") if len(le) + len(ge) else None
            b_ub = np.concatenate([haut[le], -bas[ge]]) if A_ub is not None else None
            A_eq = A[eq] if len(eq) else None
            b_eq = haut[eq] if len(eq) else None
            r = sans_doute(
                lambda reglages: linprog(
                    c,
                    A_ub=A_ub,
                    b_ub=b_ub,
                    A_eq=A_eq,
                    b_eq=b_eq,
                    bounds=np.column_stack([lb_pl, ub_pl]),
                    method="highs",
                    options=reglages,
                )
            )
            if r.status != 0 or r.x is None:
                return r.status, None, None, None
            pi = np.zeros(m)
            # Dérivées de la valeur minimisée, ramenées au second membre de la
            # contrainte PuLP et au sens de son objectif.
            if len(le):
                pi[le] = signe * r.ineqlin.marginals[: len(le)]
            if len(ge):
                pi[ge] = -signe * r.ineqlin.marginals[len(le):]
            if len(eq):
                pi[eq] = signe * r.eqlin.marginals
            dj = signe * (r.lower.marginals + r.upper.marginals)
            return 0, r.x, pi, dj

        x = pi = dj = None
        if np.any(lb > ub):
            # Bornes contradictoires : HiGHS refuserait le modèle sans conclure.
            statut, statut_solution = const.LpStatusInfeasible, const.LpSolutionInfeasible
        elif entiers.any():
            if self.optionsDict.get("gapRel") is not None:
                options["mip_rel_gap"] = float(self.optionsDict["gapRel"])
            if self.optionsDict.get("maxNodes") is not None:
                options["node_limit"] = int(self.optionsDict["maxNodes"])
            r = sans_doute(
                lambda reglages: milp(
                    c,
                    integrality=entiers.astype(int),
                    bounds=Bounds(lb, ub),
                    constraints=LinearConstraint(A, bas, haut) if m else None,
                    options=reglages,
                )
            )
            statut, statut_solution = self._statut(r.status, r.x is not None, entier=True)
            if r.x is not None and statut == const.LpStatusOptimal:
                x = np.where(entiers, np.round(r.x), r.x)
                # Les prix d'un PLNE, à la manière de CBC : ceux du PL où les
                # variables entières sont fixées à leur valeur.
                options.pop("mip_rel_gap", None)
                options.pop("node_limit", None)
                fixe_lb = np.where(entiers, x, lb)
                fixe_ub = np.where(entiers, x, ub)
                s, _, pi, dj = programme_lineaire(fixe_lb, fixe_ub)
                if s != 0:
                    pi = dj = None
        else:
            s, x, pi, dj = programme_lineaire(lb, ub)
            statut, statut_solution = self._statut(s, x is not None, entier=False)
            if statut != const.LpStatusOptimal:
                x = pi = dj = None

        for j, v in enumerate(variables):
            v.varValue = None if x is None else _propre(x[j])
            v.dj = None if dj is None else _propre(dj[j])
        for i, k in enumerate(contraintes):
            k.pi = None if pi is None else _propre(pi[i])
            if x is None:
                k.slack = None
            else:
                activite = sum(float(a) * v.varValue for v, a in k.items())
                k.slack = _propre(-(float(k.constant) + activite))
        lp.assignStatus(statut, statut_solution)
        return statut

    @staticmethod
    def _statut(code, a_une_solution, entier):
        """Le code de scipy traduit en statut PuLP, comme CBC le rapporte :
        une limite de temps atteinte avec une solution entière se dit
        « Optimal », la solution étant « Solution Found » (sol_status 2)."""
        if code == 0:
            return const.LpStatusOptimal, const.LpSolutionOptimal
        if code == 1:
            if entier and a_une_solution:
                return const.LpStatusOptimal, const.LpSolutionIntegerFeasible
            return const.LpStatusNotSolved, const.LpSolutionNoSolutionFound
        if code == 2:
            return const.LpStatusInfeasible, const.LpSolutionInfeasible
        if code == 3:
            return const.LpStatusUnbounded, const.LpSolutionUnbounded
        return const.LpStatusUndefined, const.LpSolutionNoSolutionFound


# Le code des tutoriels et des cours écrit souvent PULP_CBC_CMD(msg=0) ou
# COIN_CMD(...). Ces noms doivent continuer de résoudre, avec un mot pour dire
# que ce n'est pas CBC qui répond. Une seule fois par session Python : dans une
# page, Pyodide garde ses modules d'une exécution à l'autre, et répéter la
# phrase à chaque résolution n'apprendrait plus rien.
_cbc_signale = False


def _signaler_cbc(nom):
    global _cbc_signale
    if not _cbc_signale:
        _cbc_signale = True
        print(f"{nom} : CBC n'existe pas dans le navigateur, HiGHS le remplace.", file=sys.stderr)


class _CBC_PAR_HIGHS(HiGHS_SCIPY):
    """Ce que PuLP confie à CBC, résolu par HiGHS. Accepte les paramètres de
    COIN_CMD ; mip, timeLimit, gapRel, presolve et maxNodes sont transmis."""

    def __init__(
        self,
        mip=True,
        msg=True,
        timeLimit=None,
        gapRel=None,
        gapAbs=None,
        presolve=None,
        cuts=None,
        strong=None,
        options=None,
        warmStart=False,
        keepFiles=False,
        path=None,
        threads=None,
        logPath=None,
        timeMode="elapsed",
        maxNodes=None,
        _skip_v4_deprecation=False,
        **ignores,
    ):
        HiGHS_SCIPY.__init__(
            self,
            mip=mip,
            msg=msg,
            timeLimit=timeLimit,
            gapRel=gapRel,
            gapAbs=gapAbs,
            presolve=presolve,
            maxNodes=maxNodes,
            options=options,
        )

    def actualSolve(self, lp, **kwargs):
        _signaler_cbc(self.name)
        return HiGHS_SCIPY.actualSolve(self, lp, **kwargs)


class PULP_CBC_CMD(_CBC_PAR_HIGHS):
    name = "PULP_CBC_CMD"


class COIN_CMD(_CBC_PAR_HIGHS):
    name = "COIN_CMD"


class HiGHS(HiGHS_SCIPY):
    """pulp.HiGHS passe d'ordinaire par highspy, absent de Pyodide. C'est déjà
    HiGHS qui répond : aucun avertissement."""

    name = "HiGHS"
