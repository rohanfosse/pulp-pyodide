// La roue sous Pyodide, installée par micropip comme dans une page : les cas de tests/cas.py doivent rendre
// les valeurs de CBC (tests/attendus-cbc.json).
//
//     npm ci && node tests/pyodide/essai.mjs [dist/pulp-…whl]

import { readFile } from "node:fs/promises";
import { basename, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";

const racine = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const roue = resolve(racine, process.argv[2] ?? "dist/pulp-3.3.2+pyodide.1-py3-none-any.whl");

const debut = performance.now();
const pyodide = await loadPyodide();
await pyodide.loadPackage(["numpy", "scipy", "micropip"], { messageCallback: () => {} });
const charge = performance.now();

pyodide.FS.writeFile(`/tmp/${basename(roue)}`, await readFile(roue));
pyodide.FS.writeFile("/tmp/cas.py", await readFile(resolve(racine, "tests/cas.py")));
pyodide.FS.writeFile("/tmp/attendus.json", await readFile(resolve(racine, "tests/attendus-cbc.json")));
await pyodide.runPythonAsync(`import micropip\nawait micropip.install("emfs:/tmp/${basename(roue)}")`);
const installe = performance.now();

const releve = JSON.parse(await pyodide.runPythonAsync(`
import json, sys
sys.path.insert(0, "/tmp")
import pulp, scipy, cas
attendus = json.load(open("/tmp/attendus.json"))["cas"]
json.dumps({
    "pyodide": "${pyodide.version}",
    "python": sys.version.split()[0],
    "scipy": scipy.__version__,
    "pulp": pulp.__version__,
    "solveur": pulp.LpSolverDefault.name,
    "cas": len(attendus),
    "ecarts": cas.ecarts(cas.resoudre_tout(pulp, pulp.HiGHS_SCIPY), attendus),
})
`));
const fin = performance.now();

console.log(`Pyodide ${releve.pyodide}, Python ${releve.python}, scipy ${releve.scipy}, PuLP ${releve.pulp}`);
console.log(`chargement de Pyodide, numpy et scipy : ${((charge - debut) / 1000).toFixed(1)} s ; ` +
            `installation de la roue : ${((installe - charge) / 1000).toFixed(1)} s ; ` +
            `${releve.cas} cas résolus en ${((fin - installe) / 1000).toFixed(1)} s`);
if (releve.solveur !== "HiGHS_SCIPY") {
  console.error(`solveur par défaut inattendu : ${releve.solveur}`);
  process.exit(1);
}
if (releve.ecarts.length) {
  console.error(`écarts avec CBC :\n  ${releve.ecarts.join("\n  ")}`);
  process.exit(1);
}
console.log(`les ${releve.cas} cas rendent les valeurs de CBC`);
