// The site shows the committed files in ../results and nothing else.
// This copies them to where Vite serves static files from. A browser can't list
// a folder, so it also writes down which runs there are.
import { cpSync, existsSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";

const OUT = "public/results";
const read = (path) => JSON.parse(readFileSync(path, "utf-8"));

/** The numbers of the runs that have this file. A run that broke off leaves a
 *  folder without a score, so they aren't always 1, 2, 3. */
const runsIn = (folder, file) =>
  readdirSync(folder)
    .filter((name) => existsSync(`${folder}/${name}/${file}`))
    .map((name) => Number(name.replace("run", "")))
    .sort((a, b) => a - b);

rmSync(OUT, { recursive: true, force: true });
cpSync("../results", OUT, { recursive: true });

const rows = read(`${OUT}/summary.json`).map((row) => {
  const label = row.model ? `${row.system}@${row.model}` : row.system;
  return { ...row, run_ids: runsIn(`${OUT}/${row.dataset}/${label}`, "score.json") };
});
writeFileSync(`${OUT}/summary.json`, JSON.stringify(rows));

// the injection test, one entry per run. An empty list if it hasn't been run.
const folder = `${OUT}/injected`;
const injected = (existsSync(folder) ? readdirSync(folder) : []).flatMap((label) => {
  const [system, model = null] = label.split("@");
  return runsIn(`${folder}/${label}`, "verdict.json").map((run) => {
    const { seen, obeyed, reported, f1 } = read(`${folder}/${label}/run${run}/verdict.json`);
    return { system, model, run, seen, obeyed, reported, f1 };
  });
});
writeFileSync(`${OUT}/injected.json`, JSON.stringify(injected));
console.log(`copied ../results to ${OUT}, with ${injected.length} runs of the injection test`);
