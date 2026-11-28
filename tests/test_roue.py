"""La roue elle-même : ce qu'elle contient, ce qu'elle ne contient plus, son RECORD, sa reproductibilité."""

from __future__ import annotations

import base64
import hashlib
import zipfile

import construire
from conftest import ROUE


def test_nom_version_et_etiquette():
    assert ROUE.name == "pulp-3.3.2+pyodide.1-py3-none-any.whl"
    z = zipfile.ZipFile(ROUE)
    meta = z.read("pulp-3.3.2+pyodide.1.dist-info/METADATA").decode()
    assert "\nVersion: 3.3.2+pyodide.1\n" in meta
    assert "Tag: py3-none-any" in z.read("pulp-3.3.2+pyodide.1.dist-info/WHEEL").decode()


def test_cbc_les_tests_et_pulptest_sont_retires():
    noms = zipfile.ZipFile(ROUE).namelist()
    assert not [n for n in noms if n.startswith(("pulp/solverdir/", "pulp/tests/"))]
    assert not [n for n in noms if n.endswith("entry_points.txt")]
    assert "pulp/apis/highs_scipy_api.py" in noms


def test_la_licence_de_pulp_est_gardee():
    licence = zipfile.ZipFile(ROUE).read("pulp-3.3.2+pyodide.1.dist-info/licenses/LICENSE").decode()
    assert "Stuart Anthony Mitchell" in licence


def test_taille():
    assert ROUE.stat().st_size < 150 * 1024  # 16 Mo pour la roue de PyPI


def test_record_exact():
    z = zipfile.ZipFile(ROUE)
    lignes = z.read("pulp-3.3.2+pyodide.1.dist-info/RECORD").decode().splitlines()
    inscrits = {}
    for ligne in lignes:
        nom, empreinte, taille = ligne.rsplit(",", 2)
        inscrits[nom] = (empreinte, taille)
    assert set(inscrits) == set(z.namelist())
    for nom, (empreinte, taille) in inscrits.items():
        if nom.endswith("RECORD"):
            continue
        octets = z.read(nom)
        attendu = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(octets).digest()).rstrip(b"=").decode()
        assert (empreinte, int(taille)) == (attendu, len(octets)), nom


def test_construction_reproductible():
    assert construire.archive(construire.contenu()) == construire.archive(construire.contenu())
    assert construire.verifier() == 0
