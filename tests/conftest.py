"""La roue essayée est celle de dist/, construite au besoin, dépliée puis placée en tête du chemin d'import :
`import pulp` dans les essais charge la roue, jamais un PuLP installé à côté (celui qui sert aux valeurs
attendues de CBC)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import construire  # noqa: E402

ROUE = construire.DIST / construire.nom_de_la_roue()


def pytest_configure(config):
    if subprocess.run([sys.executable, str(RACINE / "scripts" / "construire.py"), "--verifier"],
                      capture_output=True).returncode:
        construire.construire()
    dossier = tempfile.mkdtemp(prefix="pulp-pyodide-essais-")
    zipfile.ZipFile(ROUE).extractall(dossier)
    sys.path.insert(0, dossier)
    for nom in [n for n in sys.modules if n == "pulp" or n.startswith("pulp.")]:
        del sys.modules[nom]
