"""La roue rend ce que rend PuLP 3.3.2 avec CBC : statut, objectif, valeurs, pi, slack et dj."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import cas
from conftest import RACINE, ROUE

ATTENDUS = Path(__file__).resolve().parent / "attendus-cbc.json"


def test_la_roue_rend_les_valeurs_de_cbc():
    import pulp

    assert pulp.LpSolverDefault.name == "HiGHS_SCIPY"
    attendus = json.loads(ATTENDUS.read_text(encoding="utf-8"))["cas"]
    obtenus = cas.resoudre_tout(pulp, pulp.HiGHS_SCIPY)
    assert set(obtenus) == set(attendus)
    assert cas.ecarts(obtenus, attendus) == []


def test_les_valeurs_attendues_sont_bien_celles_de_cbc():
    """Refait les valeurs attendues avec PuLP 3.3.2 complet, quand il est installé avec son CBC."""
    sonde = subprocess.run([sys.executable, "-c", "import pulp, sys; sys.exit(0 if pulp.PULP_CBC_CMD(msg=0).available() else 1)"],
                           capture_output=True, cwd="/")
    if sonde.returncode:
        pytest.skip("PuLP 3.3.2 complet, avec CBC, n'est pas installé")
    sortie = subprocess.run([sys.executable, str(RACINE / "tests" / "executer.py"), "--solveur", "cbc"],
                            capture_output=True, text=True, check=True, cwd="/")
    refaits = json.loads(sortie.stdout)
    assert refaits["pulp"] == "3.3.2"
    assert cas.ecarts(refaits["cas"], json.loads(ATTENDUS.read_text(encoding="utf-8"))["cas"]) == []


def test_la_roue_dans_un_processus_neuf():
    """Le même relevé, la roue importée dans un interpréteur neuf, comme sous Pyodide."""
    sortie = subprocess.run([sys.executable, str(RACINE / "tests" / "executer.py"), "--solveur", "roue", str(ROUE)],
                            capture_output=True, text=True, check=True, cwd="/")
    attendus = json.loads(ATTENDUS.read_text(encoding="utf-8"))["cas"]
    assert cas.ecarts(json.loads(sortie.stdout)["cas"], attendus) == []
