# pulp-pyodide

PuLP dans le navigateur : écrire un modèle PuLP ordinaire et le résoudre dans la page, sans serveur.
Pyodide exécute Python ; HiGHS, le solveur que scipy embarque, remplace CBC.

[![essais](https://github.com/rohanfosse/pulp-pyodide/actions/workflows/essais.yml/badge.svg)](https://github.com/rohanfosse/pulp-pyodide/actions/workflows/essais.yml)
[![licence MIT](https://img.shields.io/badge/licence-MIT-2357a4.svg)](LICENSE)

**[Démonstration en ligne](https://rohanfosse.github.io/pulp-pyodide/)** · [Télécharger la roue](https://github.com/rohanfosse/pulp-pyodide/releases/latest)

```python
import micropip
await micropip.install("https://rohanfosse.github.io/pulp-pyodide/pulp-3.3.2+pyodide.1-py3-none-any.whl")

from pulp import LpProblem, LpMaximize, LpVariable, value

p = LpProblem("atelier", LpMaximize)
x = LpVariable("x", lowBound=0)
y = LpVariable("y", lowBound=0)
p += 3 * x + 2 * y
p += x + y <= 4, "heures"
p += x + 3 * y <= 6, "four"
p.solve()                                   # HiGHS, dans la page

print(value(p.objective), x.varValue, y.varValue, p.constraints["heures"].pi)
# 12.0 4.0 0.0 3.0
```

## Le problème

PuLP décrit un programme linéaire en quelques lignes de Python, mais il le résout en lançant un programme
externe, CBC, livré sous forme de binaires natifs. Un navigateur n'exécute aucun programme externe : sous
Pyodide, `import pulp` marche, `prob.solve()` échoue.

Cette roue garde PuLP tel quel pour la modélisation et confie la résolution à HiGHS, déjà présent dans
Pyodide par `scipy.optimize`. Le code reste du PuLP classique (`LpProblem`, `LpVariable`, `lpSum`,
`prob += …`, `prob.solve()`, `LpStatus`, `value`, `varValue`, `pi`, `slack`, `dj`) et rend les mêmes nombres
que CBC sur les problèmes à solution unique, ce que les essais vérifient à chaque modification.

L'usage visé : des cours, des exercices corrigés et des démonstrations de recherche opérationnelle qui
tournent dans la page, sans installation et sans serveur de calcul.

## Ce que contient la roue

`pulp-3.3.2+pyodide.1-py3-none-any.whl`, 118 ko (la roue de PyPI en pèse 16 Mo) :

- **PuLP 3.3.2**, tel que publié sur PyPI, **sans CBC** (`pulp/solverdir/`, 19 fichiers, 36 Mo de binaires
  pour Windows, macOS et Linux), sans ses tests ni la commande `pulptest` ;
- **un adaptateur ajouté**, `pulp/apis/highs_scipy_api.py`, qui traduit le modèle pour
  `scipy.optimize.linprog` (programme linéaire) et `scipy.optimize.milp` (variables entières) ;
- **deux retouches** : `pulp/apis/__init__.py`, où `PULP_CBC_CMD`, `COIN_CMD` et `HiGHS` désignent désormais
  l'adaptateur et où `prob.solve()` sans argument l'emploie ; `pulp/v4_migration.py`, où les avertissements
  de migration vers PuLP 4 sont éteints.

Les écarts avec PuLP 3.3.2 s'affichent en diff unifié : `python scripts/construire.py --ecarts`. La version
de la roue porte l'étiquette locale `+pyodide.1` ; `pulp.__version__`, inchangé, vaut `3.3.2`.

### Pourquoi PuLP 3.3.2, et pas la 4

PuLP 4 n'est plus du Python pur : son cœur est une extension compilée en Rust (`pulp/_rustcore`), publiée
en roues par plateforme. Aucune n'existe pour Pyodide, et la construire demanderait la chaîne Emscripten.
La 3.3.2 est la dernière version en Python pur. Elle annonce la 4 par un `DeprecationWarning` à chaque
`LpVariable(...)` et à chaque lecture de `prob.constraints` ; dans une page, où le code s'exécute comme
`__main__`, chaque exécution en imprimerait une pluie. La roue les tait.

## Utilisation

### Dans une page

```html
<script src="https://cdn.jsdelivr.net/pyodide/v0.29.0/full/pyodide.js"></script>
<script type="module">
  const pyodide = await loadPyodide();
  await pyodide.loadPackage(["numpy", "scipy", "micropip"]);
  await pyodide.runPythonAsync(`
import micropip
await micropip.install("https://rohanfosse.github.io/pulp-pyodide/pulp-3.3.2+pyodide.1-py3-none-any.whl")
  `);
  pyodide.runPython(`
from pulp import *
p = LpProblem("demo", LpMinimize)
x = LpVariable("x", 0, 10)
p += x
p += x >= 3
p.solve()
print(LpStatus[p.status], x.varValue)
  `);
</script>
```

L'adresse GitHub Pages convient pour essayer. En production, servez la roue depuis votre site (ou un
worker), à côté de Pyodide : `micropip.install` accepte toute adresse que la page peut lire.

### Sous CPython

La roue s'installe aussi sous CPython, avec numpy et scipy (1.9 ou plus, pour `scipy.optimize.milp`) :
`pip install pulp-3.3.2+pyodide.1-py3-none-any.whl`. Elle remplace alors PuLP dans l'environnement ;
c'est ainsi que les essais la vérifient.

## Ce que rend la résolution

| Attribut | Ce qu'il vaut | Exemple |
|---|---|---|
| `contrainte.pi` | ce que gagne l'objectif optimal, dans son propre sens, quand le second membre augmente d'une unité | ressource saturée d'une maximisation : positif |
| `contrainte.slack` | second membre moins valeur de l'expression, quel que soit le sens | `<=` non saturée : positif ; `>=` non saturée : **négatif** ; saturée : 0 |
| `variable.dj` | ce que gagne l'objectif quand la variable augmente d'une unité | variable hors base d'une maximisation, à sa borne basse : négatif |

Ce sont les conventions de CBC. Pour un problème en nombres entiers, `pi` et `dj` sont, comme chez CBC,
ceux du programme linéaire où les variables entières sont fixées à leur valeur optimale : ils ne disent
pas ce que vaut une unité de plus en nombres entiers. Les prix duaux se lisent sur la relaxation,
`prob.solve(HiGHS_SCIPY(mip=False))`.

**Statuts.** `Optimal`, `Infeasible`, `Unbounded`, comme CBC. Une limite de temps atteinte avec une solution
entière donne `Optimal` et `prob.sol_status == 2` (« Solution Found »), comme CBC ; sans solution,
`Not Solved`. Quand la présolution de HiGHS conclut « impossible ou non borné » sans trancher (cas de
`max w`, `w >= 1`, `w` entier), l'adaptateur relance sans présolution, et HiGHS tranche.

## Réglages

```python
prob.solve()                                    # HiGHS, sans journal ni avertissement
prob.solve(HiGHS_SCIPY(mip=False))              # relaxation continue d'un programme en nombres entiers
prob.solve(HiGHS_SCIPY(timeLimit=10))           # limite de temps, en secondes
prob.solve(HiGHS_SCIPY(gapRel=0.05))            # accepter une solution à 5 % de l'optimum
prob.solve(HiGHS_SCIPY(presolve=False, maxNodes=10_000))
prob.solve(PULP_CBC_CMD(msg=0))                 # marche, avec une ligne d'avertissement par session
```

`PULP_CBC_CMD(...)` et `COIN_CMD(...)` acceptent leurs paramètres usuels (`msg`, `timeLimit`, `gapRel`,
`mip`, `threads`, `path`…), transmettent ceux que HiGHS comprend et écrivent une fois par session, sur la
sortie d'erreur : « PULP_CBC_CMD : CBC n'existe pas dans le navigateur, HiGHS le remplace. ». `pulp.HiGHS(...)`,
qui passe d'ordinaire par highspy, absent de Pyodide, mène aussi à l'adaptateur, sans avertissement.

## Différences avec CBC

- **Solutions à égalité.** Quand plusieurs solutions sont optimales, HiGHS peut en rendre une autre que CBC.
  De même, quand l'optimum est dégénéré (plus de contraintes actives que de variables), plusieurs jeux de
  prix duaux sont exacts, et les deux solveurs peuvent en rendre deux différents.
- **Pas de journal.** `msg=True` est accepté et n'affiche rien : le journal de HiGHS s'écrirait hors de la
  sortie du programme.
- **Aucun nombre inventé.** Problème impossible, non borné, ou limite de temps sans solution : `varValue`,
  `pi`, `slack` et `dj` valent `None`, là où CBC laisse des valeurs sans signification.
- **Des valeurs propres.** `-0.0` devient `0.0`, une valeur à 1e-9 près d'un entier devient cet entier, une
  variable entière est arrondie : `x.varValue` s'affiche `3.0`, pas `2.9999999999999996`.
- **Réglages sans effet.** `gapAbs`, `threads`, `cuts`, `strong`, `warmStart`, `keepFiles`, `logPath` sont
  acceptés et ignorés.
- **Bornes contradictoires** (`LpVariable("x", 3, 1)`) : `Infeasible`, là où CBC échoue.

## Limites

- Les contraintes SOS ne sont pas prises en charge : `prob.solve()` lève une `PulpSolverError` explicite.
- HiGHS tourne en WebAssembly, sur un seul fil : la roue vise des modèles de cours et de démonstration, pas
  des instances industrielles. Le programme linéaire de la démonstration se résout en une vingtaine de
  millisecondes ; le chargement de Pyodide, numpy et scipy prend quelques secondes, une fois par page.
- Une seule version de PuLP est suivie, la 3.3.2. Si l'amont publie une nouvelle version en Python pur, la
  construction s'arrête tant que la surcouche n'a pas été revue (empreintes des fichiers remplacés).

## Conformité et essais

Onze problèmes à solution unique (maximisation et minimisation, contraintes `<=`, `>=` et `=`, variable libre,
bornes seules, sac à dos et sa relaxation, problème mixte, binaires, impossible, non borné continu et
entier) sont résolus par PuLP 3.3.2 complet avec CBC ; leurs relevés sont dans
[`tests/attendus-cbc.json`](tests/attendus-cbc.json). La roue doit rendre les mêmes statuts, objectifs,
valeurs, `pi`, `slack` et `dj`, à 1e-6 près :

- sous CPython, par pytest, qui vérifie aussi les cas limites (sans contrainte, objectif constant ou
  absent, contrainte sans variable, bornes contradictoires, limite de temps avec et sans solution, écart
  relatif, noms de CBC, aucun avertissement de PuLP 4, SOS refusées) et la roue elle-même (contenu, `RECORD`,
  licence de PuLP conservée, construction reproductible) ;
- sous Pyodide 0.29.0 (Python 3.13.2, scipy 1.14.1), par Node, la roue installée par micropip comme dans
  une page.

```sh
python -m venv .venv
.venv/bin/pip install numpy scipy pytest "pulp==3.3.2"   # PuLP complet : les valeurs de CBC
.venv/bin/python scripts/construire.py
.venv/bin/python -m pytest
npm ci && node tests/pyodide/essai.mjs
```

Les valeurs attendues se refont par `python tests/executer.py --solveur cbc > tests/attendus-cbc.json` ; un
essai vérifie qu'elles sont toujours celles que rend CBC.

## Construire la roue

```sh
python scripts/construire.py              # dist/pulp-3.3.2+pyodide.1-py3-none-any.whl
python scripts/construire.py --verifier   # la roue de dist/ est-elle à jour de ses sources ?
python scripts/construire.py --ecarts     # les écarts avec PuLP 3.3.2
```

Le script, sans dépendance, télécharge la roue officielle de PyPI, vérifie son empreinte SHA-256, retire
CBC, vérifie que les fichiers remplacés sont bien ceux de la 3.3.2, pose la surcouche (`surcouche/`) et
réécrit `METADATA`, `WHEEL` et `RECORD`. L'archive est reproductible : fichiers triés, date et droits fixes.

## Origine

Écrit pour [Page vive](https://pagevive.fr), un manuel en ligne d'informatique et de mathématiques où le
code s'exécute dans la page : tous ses blocs Python peuvent importer `pulp`, notamment ceux du parcours
[Recherche opérationnelle](https://pagevive.fr/recherche-operationnelle). Projet indépendant, sans lien avec
les auteurs de PuLP ni de HiGHS.

## Licence

[MIT](LICENSE). La roue redistribue PuLP, sous licence MIT (Copyright (c) 2002-2005 Jean-Sebastien Roy,
modifications Copyright (c) 2007- Stuart Anthony Mitchell), dont la licence reste dans
`pulp-3.3.2+pyodide.1.dist-info/licenses/LICENSE`. HiGHS (licence MIT) vient de scipy, et Pyodide
(licence MPL-2.0) du CDN de jsDelivr : ni l'un ni l'autre n'est redistribué ici.

## Citer

Les métadonnées de citation sont dans [`CITATION.cff`](CITATION.cff) (bouton « Cite this repository » de
GitHub).
