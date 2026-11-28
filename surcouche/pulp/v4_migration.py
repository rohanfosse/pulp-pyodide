"""PuLP 4.0 migration deprecation warnings."""

from __future__ import annotations

import warnings

# Modification pulp-pyodide : False au lieu de True. PuLP 3.3 annonce la 4.0 par
# un DeprecationWarning à chaque LpVariable(...) et à chaque lecture de
# prob.constraints. Le code saisi dans une page s'exécute en général comme
# __main__, où Python affiche ces avertissements : chaque exécution en
# imprimerait une pluie, pour la syntaxe classique de PuLP, la seule qui tourne
# ici (la 4.0 n'est plus du Python pur et ne tourne pas dans le navigateur).
V4_MIGRATION_WARNINGS = False


def set_v4_migration_warnings(enabled: bool) -> None:
    """Enable or disable PuLP 4.0 migration DeprecationWarnings (default: enabled)."""

    global V4_MIGRATION_WARNINGS
    V4_MIGRATION_WARNINGS = enabled


def v4_deprecation(message: str, stacklevel: int = 2) -> None:
    if V4_MIGRATION_WARNINGS:
        warnings.warn(message, category=DeprecationWarning, stacklevel=stacklevel)
