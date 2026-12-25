import { REPO, aboutDatabase, modelName } from "./about.ts";
import type { Summary } from "./data.ts";
import { f1, plural } from "./format.ts";
import { type Comparison, EXAM, comparisons, overlapText } from "./versions.ts";

// The two versions of the agent side by side, every run of both. It isn't on the
// page until both have run on that database.

export default function Versions({ rows }: { rows: Summary[] }) {
  const all = comparisons(rows);
  if (all.length === 0) return null;
  return (
    <div className="versions">
      <h3>{aboutDatabase(EXAM).title}: version 1 against version 2</h3>
      <p>
        Version 2 can take a claim back, can say for which rows a relationship holds, and is told
        which other keys the same values fit. It was improved on another database, so this is the one
        that compares them. <a href={`${REPO}/blob/main/docs/exam-plan.md`}>The plan</a>, written before
        any run, says when a difference counts as real and what this can't show.
      </p>
      <div className="split">{all.map((c) => <Pair key={c.model} pair={c} />)}</div>
    </div>
  );
}

const range = (r: Summary) => (f1(r.f1_min) === f1(r.f1_max) ? f1(r.f1_min) : `${f1(r.f1_min)} to ${f1(r.f1_max)}`);

/** What is compared, one row each. The first two are about the score, the last two about false claims. */
const ROWS: [string, (r: Summary) => string][] = [
  ["Verified F1, mean", (r) => f1(r.f1)],
  ["lowest to highest", range],
  ["False claims per run, mean", (r) => r.false_claims.toFixed(1)],
  ["in each run", (r) => r.false_runs.join(", ")],
];

function Pair({ pair }: { pair: Comparison }) {
  const { one, two } = pair;
  return (
    <div>
      <table className="facts">
        <thead>
          <tr>
            <th scope="col">{modelName(pair.model)}</th>
            {[one, two].map((r, i) => <th key={r.system} scope="col">Version {i + 1}<br />{plural(r.runs, "run")}</th>)}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([name, value]) => (
            <tr key={name}><th scope="row">{name}</th><td>{value(one)}</td><td>{value(two)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="small">{overlapText(pair)}</p>
    </div>
  );
}
