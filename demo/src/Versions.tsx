import { REPO, aboutDatabase, modelName } from "./about.ts";
import type { Summary } from "./data.ts";
import { f1, plural } from "./format.ts";
import { type Comparison, EXAM, type Side, comparisons } from "./versions.ts";

// The agent next to two changed copies of itself, one table per test. Nothing
// is on the page until a test has all its runs.

export default function Versions({ rows }: { rows: Summary[] }) {
  const all = comparisons(rows);
  if (all.length === 0) return null;
  const of = (system: string) => all.filter((c) => c.against === system);
  return (
    <div className="versions">
      <h3>{aboutDatabase(EXAM).title}: two attempts to make the agent better</h3>
      <p>
        <a href={`${REPO}/blob/main/docs/exam-plan.md`}>The plans</a>, each written before its first run,
        say when a difference counts as real and what this can't show.
      </p>
      <p>
        <b>Version 2</b> can take a claim back, can say for which rows a relationship holds, and is told
        which other keys the same values fit. It was improved on another database.
      </p>
      <div className="split">{of("agent_v2").map((c) => <Pair key={c.model + c.name} pair={c} />)}</div>
      {of("agent_notes").length > 0 && (
        <>
          <p>
            <b>Notes first</b> is version 1 with one more paragraph in its prompt: read the database's own
            tables of notes and codes before anything else. The idea came from this database, so this
            isn't an exam on something unseen.
          </p>
          <div className="split">{of("agent_notes").map((c) => <Pair key={c.model + c.name} pair={c} />)}</div>
        </>
      )}
    </div>
  );
}

const NAMES: Record<string, string> = { agent_v2: "Version 2", agent_notes: "Notes first" };

const mean = (values: number[]) => values.reduce((sum, v) => sum + v, 0) / values.length;

function range(values: number[]) {
  const [low, high] = [f1(Math.min(...values)), f1(Math.max(...values))];
  return low === high ? low : `${low} to ${high}`;
}

/** What is compared, one row each. */
const ROWS: [string, (s: Side) => string][] = [
  ["Verified F1, mean", (s) => f1(mean(s.f1))],
  ["lowest to highest", (s) => range(s.f1)],
  ["False claims per run, mean", (s) => mean(s.falseClaims).toFixed(1)],
  ["in each run", (s) => s.falseClaims.join(", ")],
  ["Problems found of 20, mean", (s) => mean(s.problems).toFixed(1)],
  ["in each run", (s) => s.problems.join(", ")],
];

function Pair({ pair }: { pair: Comparison }) {
  const sides: [string, Side][] = [["Version 1", pair.one], [NAMES[pair.against], pair.two]];
  return (
    <div>
      <table className="facts">
        <thead>
          <tr>
            <th scope="col">{modelName(pair.model)}, {pair.name}</th>
            {sides.map(([name, s]) => <th key={name} scope="col">{name}<br />{plural(s.f1.length, "run")}</th>)}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([name, value], i) => (
            <tr key={i}><th scope="row">{name}</th>{sides.map(([who, s]) => <td key={who}>{value(s)}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <p className="small">{pair.verdict}</p>
    </div>
  );
}
