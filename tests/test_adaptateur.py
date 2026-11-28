"""L'adaptateur HiGHS_SCIPY au-delà des cas comparés à CBC : cas limites, réglages, statuts, noms de CBC."""

from __future__ import annotations

import contextlib
import io
import math
import random
import warnings

import pulp
import pytest
from pulp import (COIN_CMD, PULP_CBC_CMD, HiGHS, HiGHS_SCIPY, LpBinary, LpMaximize, LpMinimize, LpProblem,
                  LpStatus, LpVariable, constants, getSolver, listSolvers, lpSum, value)
from pulp.apis import highs_scipy_api


def lisible(v):
    """Pas de -0.0 (le cas des entiers effleurés, 2.9999999999999996, est vérifié par test_valeurs_lisibles)."""
    return v is None or v != 0.0 or math.copysign(1.0, v) == 1.0


def statut(p):
    valeurs = ([v.varValue for v in p.variables()] + [c.pi for c in p.constraints.values()]
               + [c.slack for c in p.constraints.values()])
    assert all(lisible(v) for v in valeurs), valeurs
    return LpStatus[p.status]


def test_le_solveur_par_defaut_est_highs():
    assert pulp.LpSolverDefault.name == "HiGHS_SCIPY"
    assert "HiGHS_SCIPY" in listSolvers(onlyAvailable=True)


def test_sans_contrainte_seules_les_bornes_limitent():
    p = LpProblem("sans_contrainte", LpMaximize)
    x = LpVariable("x", 0, 5)
    p += 2 * x
    p.solve()
    assert statut(p) == "Optimal" and x.varValue == 5.0 and x.dj == 2.0


def test_objectif_constant_puis_absent():
    p = LpProblem("constant", LpMinimize)
    x = LpVariable("x", 0)
    p += 7
    p += x >= 2
    p.solve()
    assert statut(p) == "Optimal" and value(p.objective) == 7.0 and x.varValue >= 2.0
    p = LpProblem("sans_objectif")
    x = LpVariable("x", 0)
    p += x >= 2
    p.solve()
    assert statut(p) == "Optimal" and x.varValue >= 2.0


def test_contrainte_sans_variable():
    p = LpProblem("vide", LpMinimize)
    x = LpVariable("x", 0)
    p += x
    p += lpSum([]) <= 5, "vraie"
    p.solve()
    assert statut(p) == "Optimal" and p.constraints["vraie"].slack == 5.0
    p = LpProblem("vide_fausse", LpMinimize)
    x = LpVariable("x", 0)
    p += x
    p += lpSum([]) >= 5
    p.solve()
    assert statut(p) == "Infeasible"


def test_bornes_contradictoires_sans_erreur():
    p = LpProblem("bornes", LpMinimize)
    x = LpVariable("x", 3, 1)
    p += x
    p += x <= 10
    p.solve()
    assert statut(p) == "Infeasible"


def test_aucune_valeur_inventee_sans_solution():
    p = LpProblem("impossible", LpMinimize)
    z = LpVariable("z", lowBound=0)
    p += z
    p += z <= -1, "negatif"
    p.solve()
    assert statut(p) == "Infeasible"
    assert z.varValue is None and z.dj is None
    assert p.constraints["negatif"].pi is None and p.constraints["negatif"].slack is None


def test_valeurs_lisibles():
    p = LpProblem("arrondis", LpMaximize)
    x = LpVariable("x", 0, cat="Integer")
    p += x
    p += 0.1 * x <= 0.3
    p.solve()
    assert x.varValue == 3.0 and repr(x.varValue) == "3.0"


def _partage(ecarts):
    """Un « market split » (Cornuéjols et Dawande) : trouver une solution exacte est très long, même pour
    30 variables, ce qui sert à éprouver la limite de temps."""
    alea = random.Random(1)
    p = LpProblem("partage", LpMinimize)
    v = [LpVariable(f"v{j}", cat=LpBinary) for j in range(30)]
    plus = [LpVariable(f"plus{i}", 0) for i in range(4)]
    moins = [LpVariable(f"moins{i}", 0) for i in range(4)]
    p += lpSum(plus) + lpSum(moins) if ecarts else lpSum(v)
    for i in range(4):
        a = [alea.randint(0, 99) for _ in range(30)]
        p += lpSum(aj * vj for aj, vj in zip(a, v)) + (plus[i] - moins[i] if ecarts else 0) == sum(a) // 2
    return p


def test_limite_de_temps_sans_solution():
    p = _partage(ecarts=False)
    p.solve(HiGHS_SCIPY(timeLimit=0.5))
    assert statut(p) == "Not Solved" and p.sol_status == constants.LpSolutionNoSolutionFound


def test_limite_de_temps_avec_une_solution():
    """Comme CBC : « Optimal », et la solution « Solution Found » (sol_status 2), non prouvée optimale."""
    p = _partage(ecarts=True)
    p.solve(HiGHS_SCIPY(timeLimit=1))
    assert statut(p) == "Optimal" and p.sol_status == constants.LpSolutionIntegerFeasible
    assert all(v.varValue in (0.0, 1.0) for v in p.variables() if v.name.startswith("v"))


def test_ecart_relatif_transmis():
    alea = random.Random(3)
    q = LpProblem("sac_multiple", LpMaximize)
    v = [LpVariable(f"s{i}", cat=LpBinary) for i in range(60)]
    q += lpSum(alea.randint(10, 100) * vi for vi in v)
    for _ in range(6):
        poids = [alea.randint(5, 60) for _ in range(60)]
        q += lpSum(pj * vi for pj, vi in zip(poids, v)) <= sum(poids) // 2
    q.solve(HiGHS_SCIPY(gapRel=0.5))
    approche = value(q.objective)
    q.solve()
    assert statut(q) == "Optimal" and 0.5 * value(q.objective) <= approche <= value(q.objective)


def test_aucun_avertissement_de_pulp_4():
    with warnings.catch_warnings(record=True) as avertissements:
        warnings.simplefilter("always")
        p = LpProblem("alias", LpMaximize)
        x = LpVariable("x", 0, 3)
        p += x
        p += x <= 2, "plafond"
        p.constraints["plafond"]
    assert not avertissements, [str(a.message) for a in avertissements]


def test_les_noms_de_cbc_resolvent_par_highs_avec_un_seul_avertissement():
    highs_scipy_api._cbc_signale = False
    p = LpProblem("alias", LpMaximize)
    x = LpVariable("x", 0, 3)
    p += x
    p += x <= 2
    erreur = io.StringIO()
    with contextlib.redirect_stderr(erreur):
        p.solve(PULP_CBC_CMD(msg=0))
        assert LpStatus[p.status] == "Optimal" and x.varValue == 2.0
        p.solve(COIN_CMD(msg=True, timeLimit=10, gapRel=0.01, threads=2))
        assert LpStatus[p.status] == "Optimal" and x.varValue == 2.0
        p.solve(PULP_CBC_CMD(msg=False, mip=False, timeLimit=5))
    assert erreur.getvalue().splitlines() == ["PULP_CBC_CMD : CBC n'existe pas dans le navigateur, HiGHS le remplace."]
    p.solve(HiGHS(msg=False))  # d'ordinaire highspy : répond aussi, sans avertissement
    assert LpStatus[p.status] == "Optimal"
    assert getSolver("PULP_CBC_CMD").name == "PULP_CBC_CMD"


def test_sos_refuse_clairement():
    p = LpProblem("sos", LpMaximize)
    x = [LpVariable(f"x{i}", 0, 1) for i in range(3)]
    p += lpSum(x)
    p.sos1["groupe"] = {v: i for i, v in enumerate(x)}
    with pytest.raises(pulp.PulpSolverError, match="SOS"):
        p.solve()
