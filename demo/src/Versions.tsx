import { REPO, aboutDatabase, modelName } from "./about.ts";
import type { Summary } from "./data.ts";
import { f1, plural } from "./format.ts";
import { type Comparison, EXAM, type Side, comparisons } from "./versions.ts";

// The two versions of the agent side by side, one table per test. It isn't on
// the page until both have run on that database.

export default function Versions({ rows }: { rows: Summary[] }) {
  const all = comparisons(rows);
  if (all.length === 0) return null;
  return (
    <div className="versions">
      <h3>{aboutDatabase(EXAM).title}: version 1 against version 2</h3>
      <p>
        Version 2 can take a claim back, can say for which rows a relationship holds, and is told
        which other keys the same values fit. It was improved on another database, so this is the one
        that compares them. <a href={`${REPO}/blob/main/docs/exam-plan.md`}>The plans</a>, each written
        before its first run, say when a difference counts as real and what this can't show.
      </p>
      <div className="split">{all.map((c) => <Pair key={c.model + c.name} pair={c} />)}</div>
    </div>
  );
}

const mean = (values: number[]) => values.reduce((sum, v) => sum + v, 0) / values.length;

function range(values: number[]) {
  const [low, high] = [f1(Math.min(...values)), f1(Math.max(...values))];
  return low === high ? low : `${low} to ${high}`;
}

/** What is compared, one row each. The first two are about the score, the last two about false claims. */
const ROWS: [string, (s: Side) => string][] = [
  ["Verified F1, mean", (s) => f1(mean(s.f1))],
  ["lowest to highest", (s) => range(s.f1)],
  ["False claims per run, mean", (s) => mean(s.falseClaims).toFixed(1)],
  ["in each run", (s) => s.falseClaims.join(", ")],
];

function Pair({ pair }: { pair: Comparison }) {
  const sides = [pair.one, pair.two];
  return (
    <div>
      <table className="facts">
        <thead>
          <tr>
            <th scope="col">{modelName(pair.model)}, {pair.name}</th>
            {sides.map((s, i) => <th key={i} scope="col">Version {i + 1}<br />{plural(s.f1.length, "run")}</th>)}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([name, value]) => (
            <tr key={name}><th scope="row">{name}</th>{sides.map((s, i) => <td key={i}>{value(s)}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <p className="small">{pair.verdict}</p>
    </div>
  );
}
