# Journal des versions

Les versions de pulp-pyodide (`MAJEURE.MINEURE.CORRECTIF`) ; la roue porte la version de PuLP suivie de
l'étiquette locale `+pyodide.N`, qui augmente à chaque changement de la surcouche.

## 1.0.0 (28/11/2026)

Première version publique, roue `pulp-3.3.2+pyodide.1`.

- PuLP 3.3.2 sans CBC, ses tests ni `pulptest` : 118 ko au lieu de 16 Mo.
- Adaptateur `HiGHS_SCIPY` (`scipy.optimize.linprog` et `milp`), solveur par défaut de `prob.solve()` ;
  `PULP_CBC_CMD`, `COIN_CMD` et `HiGHS` y mènent.
- Avertissements de migration vers PuLP 4 éteints.
- Conformité avec CBC sur onze problèmes, sous CPython et sous Pyodide 0.29.0 ; construction reproductible
  depuis la roue de PyPI, empreintes vérifiées ; page de démonstration.

L'adaptateur vient de [Page vive](https://pagevive.fr), où il sert depuis le 17/10/2026.
