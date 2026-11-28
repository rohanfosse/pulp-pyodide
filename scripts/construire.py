"""Construit la roue pulp-pyodide à partir de la roue officielle de PuLP 3.3.2.

    python scripts/construire.py              construit dist/pulp-3.3.2+pyodide.1-py3-none-any.whl
    python scripts/construire.py --verifier   vérifie que la roue de dist/ est à jour de ses sources
    python scripts/construire.py --ecarts     affiche les écarts avec PuLP 3.3.2, en diff unifié

Étapes : télécharger la roue de PyPI (gardée dans .cache/) et vérifier son empreinte ; retirer CBC
(pulp/solverdir), les tests de PuLP et la commande pulptest ; vérifier que les fichiers que la surcouche
remplace sont bien ceux de la 3.3.2 ; poser la surcouche (surcouche/) ; réécrire METADATA, WHEEL et
RECORD ; écrire une archive reproductible (fichiers triés, date fixe, droits fixes).

Bibliothèque standard seulement.
"""

from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SURCOUCHE = RACINE / "surcouche"
CACHE = RACINE / ".cache"
DIST = RACINE / "dist"

NOM = "pulp"
VERSION_AMONT = "3.3.2"
VERSION = f"{VERSION_AMONT}+pyodide.1"
AMONT = {
    "fichier": f"pulp-{VERSION_AMONT}-py3-none-any.whl",
    "url": "https://files.pythonhosted.org/packages/dd/6e/d674f1dde91c71e2ac19e5e5cf1ee6d5845e3aefecd9c39ed9c4b0c9a696/"
           f"pulp-{VERSION_AMONT}-py3-none-any.whl",
    "sha256": "631b166f72086971a9597f7a0233ababa99bb8d50a01cd543f7758be5a9f86c0",
}
# Les fichiers de PuLP que la surcouche remplace, avec l'empreinte de leur version d'origine : si l'amont
# change, la construction s'arrête au lieu de poser une surcouche écrite pour un autre fichier.
REMPLACES = {
    "pulp/apis/__init__.py": "3f3d47c31c442ee0c12c4fafba9cc16dbe889c65c40852990156979546441738",
    "pulp/v4_migration.py": "d2c0f898aeb22f1569b4a2716ccfd3aac54f38ce881fab9699f8eecd677328f4",
}
RETIRES = ("pulp/solverdir/", "pulp/tests/")
DIST_INFO_AMONT = f"pulp-{VERSION_AMONT}.dist-info/"
DIST_INFO = f"pulp-{VERSION}.dist-info/"
DATE_FIXE = (2026, 1, 1, 0, 0, 0)


def sha256(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()


def roue_amont() -> zipfile.ZipFile:
    """La roue officielle, téléchargée une fois puis lue dans .cache/, après vérification de son empreinte."""
    chemin = CACHE / AMONT["fichier"]
    if not chemin.is_file():
        CACHE.mkdir(exist_ok=True)
        print(f"téléchargement de {AMONT['fichier']} depuis PyPI…", file=sys.stderr)
        with urllib.request.urlopen(AMONT["url"], timeout=120) as reponse:  # noqa: S310 (adresse fixe, empreinte vérifiée)
            chemin.write_bytes(reponse.read())
    octets = chemin.read_bytes()
    if sha256(octets) != AMONT["sha256"]:
        chemin.unlink()
        raise SystemExit(f"empreinte inattendue pour {AMONT['fichier']} : fichier retiré du cache, relancer.")
    return zipfile.ZipFile(io.BytesIO(octets))


def fichiers_de_la_surcouche() -> dict[str, bytes]:
    return {p.relative_to(SURCOUCHE).as_posix(): p.read_bytes()
            for p in sorted(SURCOUCHE.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def contenu() -> dict[str, bytes]:
    """Les fichiers de la roue, chemin -> octets, sans RECORD (ajouté à l'écriture)."""
    amont = roue_amont()
    fichiers: dict[str, bytes] = {}
    for source in amont.namelist():
        if source.endswith("/") or source.startswith(RETIRES):
            continue
        nom = source
        if source.startswith(DIST_INFO_AMONT):
            reste = source[len(DIST_INFO_AMONT):]
            if reste in ("RECORD", "WHEEL", "entry_points.txt"):  # réécrits, ou retiré (pulptest)
                continue
            nom = DIST_INFO + reste
        fichiers[nom] = amont.read(source)
    for chemin, attendu in REMPLACES.items():
        if chemin not in fichiers:
            raise SystemExit(f"{chemin} manque dans la roue amont")
        if sha256(fichiers[chemin]) != attendu:
            raise SystemExit(f"{chemin} n'est pas celui de PuLP {VERSION_AMONT} (empreinte {sha256(fichiers[chemin])})")
    fichiers.update(fichiers_de_la_surcouche())
    meta = fichiers[DIST_INFO + "METADATA"].decode("utf-8")
    meta = meta.replace(f"\nVersion: {VERSION_AMONT}\n", f"\nVersion: {VERSION}\n", 1)
    if f"\nVersion: {VERSION}\n" not in meta:
        raise SystemExit("METADATA : ligne Version introuvable")
    fichiers[DIST_INFO + "METADATA"] = meta.encode("utf-8")
    fichiers[DIST_INFO + "WHEEL"] = (
        "Wheel-Version: 1.0\nGenerator: pulp-pyodide (scripts/construire.py)\n"
        "Root-Is-Purelib: true\nTag: py3-none-any\n").encode("utf-8")
    return fichiers


def record(fichiers: dict[str, bytes]) -> bytes:
    lignes = []
    for nom in sorted(fichiers):
        empreinte = base64.urlsafe_b64encode(hashlib.sha256(fichiers[nom]).digest()).rstrip(b"=").decode()
        lignes.append(f"{nom},sha256={empreinte},{len(fichiers[nom])}")
    lignes.append(f"{DIST_INFO}RECORD,,")
    return ("\n".join(lignes) + "\n").encode("utf-8")


def archive(fichiers: dict[str, bytes]) -> bytes:
    """Une archive reproductible : mêmes sources, mêmes octets (à version de zlib égale)."""
    complets = {**fichiers, DIST_INFO + "RECORD": record(fichiers)}
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for nom in sorted(complets, key=lambda n: (n.startswith(DIST_INFO), n)):  # dist-info à la fin
            info = zipfile.ZipInfo(nom, DATE_FIXE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, complets[nom], compresslevel=9)
    return tampon.getvalue()


def nom_de_la_roue() -> str:
    return f"{NOM}-{VERSION}-py3-none-any.whl"


def construire() -> Path:
    octets = archive(contenu())
    DIST.mkdir(exist_ok=True)
    chemin = DIST / nom_de_la_roue()
    chemin.write_bytes(octets)
    print(f"{chemin.relative_to(RACINE)} : {len(octets) / 1024:.0f} ko, sha256 {sha256(octets)}")
    return chemin


def verifier() -> int:
    """Compare le contenu (le RECORD), pas les octets compressés, qui dépendent de la version de zlib."""
    chemin = DIST / nom_de_la_roue()
    if not chemin.is_file():
        print(f"{chemin.relative_to(RACINE)} manque : lancer python scripts/construire.py", file=sys.stderr)
        return 1
    attendu = record(contenu())
    present = zipfile.ZipFile(chemin).read(DIST_INFO + "RECORD")
    if present != attendu:
        print(f"{chemin.relative_to(RACINE)} n'est plus à jour de ses sources : la reconstruire", file=sys.stderr)
        return 1
    print(f"{chemin.relative_to(RACINE)} est à jour de ses sources")
    return 0


def ecarts() -> int:
    amont = roue_amont()
    for chemin, octets in fichiers_de_la_surcouche().items():
        avant = amont.read(chemin).decode("utf-8").splitlines(keepends=True) if chemin in amont.namelist() else []
        apres = octets.decode("utf-8").splitlines(keepends=True)
        sys.stdout.writelines(difflib.unified_diff(avant, apres, f"pulp-{VERSION_AMONT}/{chemin}", f"surcouche/{chemin}"))
    for prefixe in RETIRES:
        infos = [i for i in amont.infolist() if i.filename.startswith(prefixe) and not i.is_dir()]
        print(f"retiré : {prefixe} ({len(infos)} fichiers, {sum(i.file_size for i in infos) / 1e6:.1f} Mo décompressés)")
    print(f"retiré : la commande pulptest ({DIST_INFO_AMONT}entry_points.txt)")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = p.add_mutually_exclusive_group()
    g.add_argument("--verifier", action="store_true", help="la roue de dist/ est-elle à jour de ses sources ?")
    g.add_argument("--ecarts", action="store_true", help="les écarts avec PuLP 3.3.2, en diff unifié")
    a = p.parse_args(argv)
    if a.verifier:
        return verifier()
    if a.ecarts:
        return ecarts()
    construire()
    return 0


if __name__ == "__main__":
    sys.exit(main())
