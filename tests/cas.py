"""Les problèmes de la conformité : résolus par CBC (PuLP 3.3.2 complet) pour les valeurs attendues, puis par
la roue (HiGHS), sous CPython et sous Pyodide. Chacun a une solution optimale unique : quand plusieurs
solutions sont optimales, HiGHS et CBC peuvent légitimement en rendre deux différentes.

Ce module n'importe pas PuLP : il reçoit le module (celui de la roue, ou PuLP complet) et la fabrique du
solveur, pour que le même code tourne des deux côtés.
"""

from __future__ import annotations

TOLERANCE = 1e-6


def _atelier(pulp, solveur):
    """Programme linéaire en maximisation : contraintes <= saturée et non saturée, >= non saturée."""
    p = pulp.LpProblem("atelier", pulp.LpMaximize)
    x = pulp.LpVariable("x", lowBound=0)
    y = pulp.LpVariable("y", lowBound=0)
    p += 3 * x + 2 * y
    p += x + y <= 4, "heures"
    p += x + 3 * y <= 6, "four"
    p += x >= 1, "minimum"
    p.solve(solveur())
    return p


def _regime(pulp, solveur):
    """Programme linéaire en minimisation, deux contraintes >= saturées."""
    p = pulp.LpProblem("regime", pulp.LpMinimize)
    x = pulp.LpVariable("x", lowBound=0)
    y = pulp.LpVariable("y", lowBound=0)
    p += 2 * x + 3 * y
    p += x + y >= 4, "energie"
    p += x + 3 * y >= 6, "proteines"
    p.solve(solveur())
    return p


def _libres(pulp, solveur):
    """Variable libre, borne haute seule (non atteinte), contrainte d'égalité.

    Avec une borne y <= 4, l'optimum x = -3, y = 4 saturerait trois contraintes dans le plan : le problème
    serait dégénéré, ses prix duaux ne seraient pas uniques, et HiGHS et CBC en rendent alors deux jeux
    différents, exacts tous les deux. La borne 5 lève la dégénérescence."""
    p = pulp.LpProblem("libres", pulp.LpMinimize)
    x = pulp.LpVariable("x")
    y = pulp.LpVariable("y", None, 5)
    p += x - y
    p += x >= -3, "plancher"
    p += x + y == 1, "somme"
    p.solve(solveur())
    return p


def _bornes(pulp, solveur):
    """Seules les bornes limitent : aucune contrainte saturée, coût réduit non nul."""
    p = pulp.LpProblem("bornes", pulp.LpMaximize)
    x = pulp.LpVariable("x", 0, 5)
    y = pulp.LpVariable("y", 0, 2)
    p += 2 * x + y
    p += x + y <= 10, "large"
    p.solve(solveur())
    return p


def _sac(pulp, solveur, mip=True):
    """Sac à dos en nombres entiers, et sa relaxation continue."""
    p = pulp.LpProblem("sac", pulp.LpMaximize)
    objets = [pulp.LpVariable(f"o{i}", 0, 1, cat=pulp.LpInteger) for i in range(4)]
    p += pulp.lpSum(g * o for g, o in zip([10, 13, 7, 8], objets))
    p += pulp.lpSum(w * o for w, o in zip([5, 7, 4, 3], objets)) <= 10, "poids"
    p.solve(solveur(mip=mip))
    return p


def _mixte(pulp, solveur):
    """Une variable entière et une continue : prix duaux du programme aux entiers fixés, comme CBC."""
    p = pulp.LpProblem("mixte", pulp.LpMaximize)
    x = pulp.LpVariable("x", lowBound=0, cat=pulp.LpInteger)
    y = pulp.LpVariable("y", lowBound=0)
    p += 5 * x + 3 * y
    p += 6 * x + 4 * y <= 25, "machine"
    p += x + 2 * y <= 6, "main_d_oeuvre"
    p.solve(solveur())
    return p


def _binaires(pulp, solveur):
    p = pulp.LpProblem("binaires", pulp.LpMaximize)
    b = [pulp.LpVariable(f"b{i}", cat=pulp.LpBinary) for i in range(3)]
    p += pulp.lpSum((i + 1) * v for i, v in enumerate(b))
    p += pulp.lpSum(b) <= 2, "deux_au_plus"
    p.solve(solveur())
    return p


def _impossible(pulp, solveur):
    p = pulp.LpProblem("impossible", pulp.LpMinimize)
    z = pulp.LpVariable("z", lowBound=0)
    p += z
    p += z <= -1, "negatif"
    p.solve(solveur())
    return p


def _non_borne(pulp, solveur, categorie):
    p = pulp.LpProblem("non_borne", pulp.LpMaximize)
    w = pulp.LpVariable("w", lowBound=0, cat=categorie)
    p += w
    p += w >= 1, "au_moins_un"
    p.solve(solveur())
    return p


CAS = {
    "pl_maximisation": _atelier,
    "pl_minimisation": _regime,
    "pl_variable_libre_et_egalite": _libres,
    "pl_bornes_seules": _bornes,
    "plne_sac_a_dos": _sac,
    "plne_relaxation": lambda pulp, solveur: _sac(pulp, solveur, mip=False),
    "plne_mixte": _mixte,
    "plne_binaires": _binaires,
    "impossible": _impossible,
    "non_borne_continu": lambda pulp, solveur: _non_borne(pulp, solveur, "Continuous"),
    "non_borne_entier": lambda pulp, solveur: _non_borne(pulp, solveur, "Integer"),
}


def releve(pulp, p) -> dict:
    """Ce que rend une résolution : le statut, et, quand il est optimal, l'objectif, les valeurs, pi, slack, dj."""
    statut = pulp.LpStatus[p.status]
    if statut != "Optimal":
        return {"statut": statut}
    contraintes = p.constraints
    return {
        "statut": statut,
        "objectif": pulp.value(p.objective),
        "valeurs": {v.name: v.varValue for v in p.variables()},
        "dj": {v.name: v.dj for v in p.variables()},
        "pi": {n: c.pi for n, c in contraintes.items()},
        "slack": {n: c.slack for n, c in contraintes.items()},
    }


def resoudre_tout(pulp, solveur) -> dict:
    return {nom: releve(pulp, fabrique(pulp, solveur)) for nom, fabrique in CAS.items()}


def ecarts(obtenu: dict, attendu: dict) -> list[str]:
    """Les écarts entre deux relevés complets, à TOLERANCE près ; liste vide s'ils concordent."""
    sortie = []
    for nom, a in attendu.items():
        o = obtenu.get(nom)
        if o is None:
            sortie.append(f"{nom} : absent")
            continue
        if o["statut"] != a["statut"]:
            sortie.append(f"{nom} : statut {o['statut']} au lieu de {a['statut']}")
            continue
        if a["statut"] != "Optimal":
            continue
        if abs(o["objectif"] - a["objectif"]) > TOLERANCE:
            sortie.append(f"{nom} : objectif {o['objectif']} au lieu de {a['objectif']}")
        for champ in ("valeurs", "dj", "pi", "slack"):
            for cle, va in a[champ].items():
                vo = o[champ].get(cle)
                if vo is None or va is None or abs(vo - va) > TOLERANCE:
                    sortie.append(f"{nom} : {champ}[{cle}] {vo} au lieu de {va}")
    return sortie
