"""Résout les cas de tests/cas.py et écrit leur relevé en JSON sur la sortie.

    python tests/executer.py --solveur cbc > tests/attendus-cbc.json     PuLP 3.3.2 complet, avec CBC
    python tests/executer.py --solveur roue dist/pulp-…whl               la roue, par HiGHS

Les valeurs attendues viennent de PuLP 3.3.2 installé avec son CBC (pip install pulp==3.3.2) ; la roue est
importée depuis l'archive dépliée, placée en tête du chemin d'import.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--solveur", choices=("cbc", "roue"), required=True)
    p.add_argument("roue", nargs="?", type=Path, help="la roue à essayer (--solveur roue)")
    a = p.parse_args(argv)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if a.solveur == "roue":
        if a.roue is None:
            p.error("--solveur roue demande le chemin de la roue")
        dossier = tempfile.mkdtemp(prefix="pulp-pyodide-")
        zipfile.ZipFile(a.roue).extractall(dossier)
        sys.path.insert(0, dossier)
    import pulp  # noqa: E402

    import cas  # noqa: E402

    if a.solveur == "roue":
        if pulp.LpSolverDefault.name != "HiGHS_SCIPY":
            raise SystemExit(f"ce n'est pas la roue qui répond : solveur par défaut {pulp.LpSolverDefault.name}")
        solveur = pulp.HiGHS_SCIPY
    else:
        if not pulp.PULP_CBC_CMD(msg=0).available():
            raise SystemExit("CBC indisponible : installer PuLP 3.3.2 complet (pip install pulp==3.3.2)")
        def solveur(mip=True):
            return pulp.PULP_CBC_CMD(msg=0, mip=mip)
    releves = cas.resoudre_tout(pulp, solveur)
    json.dump({"pulp": pulp.__version__, "solveur": a.solveur, "cas": releves}, sys.stdout, indent=2, sort_keys=True)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
