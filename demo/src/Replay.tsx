import { useEffect, useState } from "react";
import { Report, Score, Step, Summary, loadReport, loadScore, loadSteps } from "./data";

// One run, replayed. For a system with a model: every step it took, the SQL it
// ran, what came back, and which claims the verifier accepted or sent back.
// For a system with no model there are no steps, so it shows the claims.

export default function Replay({ system }: { system: Summary }) {
  const [run, setRun] = useState(1);
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [score, setScore] = useState<Score | null>(null);
  const [at, setAt] = useState(0);

  useEffect(() => {
    let current = true;
    Promise.all([loadSteps(system, run), loadReport(system, run), loadScore(system, run)]).then(
      ([s, r, sc]) => {
        if (!current) return;
        setSteps(s);
        setReport(r);
        setScore(sc);
        setAt(0);
      },
    );
    return () => { current = false; };
  }, [system, run]);

  if (!report || !score) return <section className="replay">Loading this run</section>;

  const step = steps?.[at];
  return (
    <section className="replay">
      <div className="replay-head">
        <h2>{steps ? "Replay the run" : "What it claimed"}</h2>
        {system.runs > 1 && (
          <div className="runs">
            {Array.from({ length: system.runs }, (_, i) => (
              <button key={i} className={run === i + 1 ? "tab on" : "tab"} onClick={() => setRun(i + 1)}>
                Run {i + 1}
              </button>
            ))}
          </div>
        )}
        <p className="tally">
          {score.correct} correct, {score.false} false, {score.missed} missed
          {report.run && `. ${report.run.steps} steps, about $${report.run.usd.toFixed(2)}, stopped on ${report.run.stopped}`}
        </p>
      </div>

      {steps && step ? (
        <div className="stepper">
          <ol className="strata" aria-label="Steps">
            {steps.map((s, i) => (
              <li key={s.step}>
                <button className={i === at ? "stratum on" : "stratum"} onClick={() => setAt(i)}>
                  <span className="n">{s.step}</span>
                  <span className="what">{describe(s)}</span>
                  {s.calls.some((c) => c.error) && <span className="flag bad">sent back</span>}
                  {s.calls.some((c) => c.call.name.startsWith("record_") && !c.error) &&
                    <span className="flag good">claim accepted</span>}
                </button>
              </li>
            ))}
          </ol>
          <div className="detail">
            <div className="pager">
              <button onClick={() => setAt(Math.max(0, at - 1))} disabled={at === 0}>Previous step</button>
              <span>Step {step.step} of {steps.length}</span>
              <button onClick={() => setAt(Math.min(steps.length - 1, at + 1))} disabled={at === steps.length - 1}>
                Next step
              </button>
            </div>
            {step.text && <p className="said">{step.text}</p>}
            {step.calls.map(({ call, result, error }) => (
              <article key={call.id} className={error ? "call bad" : "call"}>
                <h3>{call.name}</h3>
                <Input input={call.input} />
                <Result text={result} />
              </article>
            ))}
          </div>
        </div>
      ) : (
        <Claims report={report} score={score} />
      )}
    </section>
  );
}

function describe(step: Step) {
  const names = step.calls.map((c) => c.call.name);
  if (names.length === 0) return "talks, calls nothing";
  const first = names[0].replace(/_/g, " ");
  return names.length === 1 ? first : `${first} and ${names.length - 1} more`;
}

/** A tool call's arguments. SQL gets a code block, the rest a plain list. */
function Input({ input }: { input: Record<string, unknown> }) {
  const sql = (input.query ?? input.evidence_query) as string | undefined;
  const rest = Object.entries(input).filter(([k]) => k !== "query" && k !== "evidence_query");
  return (
    <>
      {rest.length > 0 && (
        <dl className="args">
          {rest.map(([k, v]) => (
            <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd>{String(v)}</dd></div>
          ))}
        </dl>
      )}
      {sql && <pre className="sql">{sql.trim()}</pre>}
    </>
  );
}

/** A tool result. Query results come back as JSON with columns and rows. */
function Result({ text }: { text: string }) {
  let parsed: unknown = null;
  try { parsed = JSON.parse(text); } catch { /* plain text such as "accepted" */ }
  const table = parsed as { columns?: string[]; rows?: unknown[][]; truncated?: boolean } | null;
  if (table && Array.isArray(table.columns) && Array.isArray(table.rows)) {
    return (
      <div className="rows">
        <table>
          <thead><tr>{table.columns.map((c, i) => <th key={i}>{c}</th>)}</tr></thead>
          <tbody>
            {table.rows.map((row, i) => (
              <tr key={i}>{row.map((v, j) => <td key={j}>{v === null ? "NULL" : String(v)}</td>)}</tr>
            ))}
          </tbody>
        </table>
        {table.truncated && <p className="more">More rows exist. The model only sees these.</p>}
      </div>
    );
  }
  return <p className="result">{text.length > 1500 ? text.slice(0, 1500) + " (cut)" : text}</p>;
}

function Claims({ report, score }: { report: Report; score: Score }) {
  const queries = new Map(report.queries.map((q) => [q.id, q.sql]));
  const wrong = new Set([...score.relationships.wrong, ...score.relationships.unsupported]);
  const unmatched = new Set(score.issues.unmatched);
  const allowed = new Set(score.issues.allowed);
  return (
    <div className="claims">
      <div>
        <h3>{report.relationships.length} relationships</h3>
        <ul>
          {report.relationships.map((rel) => {
            const name = `${rel.from} -> ${rel.to}`;
            return (
              <li key={name} className={wrong.has(name) ? "claim bad" : "claim"}>
                <code>{rel.from}</code> refers to <code>{rel.to}</code>
                {wrong.has(name) && <span className="flag bad">not a real relationship</span>}
              </li>
            );
          })}
        </ul>
      </div>
      <div>
        <h3>{report.issues.length} data problems</h3>
        <ul>
          {report.issues.map((issue, i) => {
            const name = `${issue.table}: ${issue.description}`;
            const verdict = unmatched.has(name) ? "bad" : allowed.has(name) ? "meh" : "";
            return (
              <li key={i} className={`claim ${verdict}`}>
                <code>{issue.table}</code> {issue.description} ({issue.rows} rows)
                {verdict === "bad" && <span className="flag bad">nothing was planted here</span>}
                {verdict === "meh" && <span className="flag">true, not planted, not counted</span>}
                <details>
                  <summary>Show the query</summary>
                  <pre className="sql">{(queries.get(issue.evidence) ?? "").trim()}</pre>
                </details>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
