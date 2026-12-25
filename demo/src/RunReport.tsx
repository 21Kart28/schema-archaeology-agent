import { Sql } from "./Call.tsx";
import { type Issue, type Relationship, type RunFiles, type Verdict, type Verdicts, claimName, issueName } from "./data.ts";
import { plural } from "./format.ts";
import TableMap, { type Line } from "./TableMap.tsx";

// What a run handed in, marked against the answer key: the map with right,
// wrong and missed relationships, and every data problem with its query.

const MARK: Record<Verdict, string> = {
  right: "Right",
  wrong: "Wrong",
  allowed: "True, not counted",
  conditional: "True for some rows, not counted",
};

export default function RunReport({ files, verdicts }: { files: RunFiles; verdicts: Verdicts }) {
  const { report, score } = files;
  const queries = new Map(report.queries.map((q) => [q.id, q.sql]));
  const claimed = report.relationships.map((r): Line => ({ from: r.from, to: r.to, when: r.when, state: verdicts.relationship(r) }));
  const missed = score.relationships.missed.map((name): Line => {
    const [from, to] = name.split(" -> ");
    return { from, to, state: "missed" };
  });
  const lines = [...claimed, ...missed];
  // wrong ones first: they are what a careful reader looks for
  const rank: Verdict[] = ["wrong", "allowed", "conditional", "right"];
  const relationships = report.relationships
    .map((claim) => ({ claim, verdict: verdicts.relationship(claim) }))
    .sort((a, b) => rank.indexOf(a.verdict) - rank.indexOf(b.verdict));
  const issues = report.issues
    .map((issue) => ({ issue, verdict: verdicts.issue(issue) }))
    .sort((a, b) => rank.indexOf(a.verdict) - rank.indexOf(b.verdict));
  const turnedDown = report.rejected ?? [];
  const takenBack = report.retracted ?? [];

  return (
    <div className="report">
      {report.summary && <blockquote><p>{report.summary}</p><footer>The model's own summary</footer></blockquote>}

      <h3>How the tables relate</h3>
      <p>{sumUp(claimed, missed.length, "relationship")}</p>
      {lines.length > 0 && <TableMap lines={lines} title="Every relationship this run claimed or missed" />}
      <details>
        <summary>The same as a list</summary>
        <ul className="plain">
          {relationships.map(({ claim: r, verdict }) => {
            const why = verdicts.why(claimName(r));
            return (
              <li key={claimName(r)}>
                <Mark verdict={verdict} /> <span><Refers claim={r} />
                {r.stats?.orphans ? `, ${plural(r.stats.orphans, "row")} pointing nowhere` : ""}{r.note && `. ${r.note}`}{why && ` (${why})`}</span>
              </li>
            );
          })}
          {missed.map((m) => <li key={m.from + m.to}><span className="mark missed">Missed</span> <span><b>{m.from}</b> refers to <b>{m.to}</b></span></li>)}
        </ul>
      </details>

      <h3>Data problems</h3>
      <p>{sumUp(issues.map((i) => ({ state: i.verdict })), score.issues.missed.length, "data problem")}</p>
      <ul className="problems">
        {issues.map(({ issue, verdict }, i) => (
          <Problem key={i} issue={issue} verdict={verdict} sql={queries.get(issue.evidence)} why={verdicts.why(issueName(issue))} />
        ))}
        {score.issues.missed.map((name) => (
          <li key={name}><span className="mark missed">Missed</span> <span>{name.replace(/-/g, " ")}</span></li>
        ))}
      </ul>

      {takenBack.length > 0 && (
        <>
          <h3>Taken back by the model</h3>
          <p>The verifier had accepted {takenBack.length === 1 ? "this claim" : `these ${takenBack.length} claims`}, and the model decided that {takenBack.length === 1 ? "it was" : "they were"} wrong. None of this counts.</p>
          <ul className="plain">
            {takenBack.map((c) => {
              const key = verdicts.retracted(c);
              return (
                <li key={c.id}>
                  <span className="mark">{key === "wrong" ? "Rightly" : key === "right" ? "By mistake" : "Taken back"}</span>{" "}
                  <span>{c.type === "relationship" ? <Refers claim={c} /> : <><b>{c.table}</b> {c.description}</>}
                  <span className="quiet"> {c.reason}</span></span>
                </li>
              );
            })}
          </ul>
        </>
      )}

      {turnedDown.length > 0 && (
        <>
          <h3>Stopped by the verifier</h3>
          <p>{plural(turnedDown.length, "claim")} didn't hold up when checked against the data, so {turnedDown.length === 1 ? "it was" : "they were"} never recorded.</p>
          <ul className="plain">
            {turnedDown.map((c, i) => (
              <li key={i}>
                <span className="mark wrong">Rejected</span>{" "}
                <span>{c.type === "relationship" ? <Refers claim={c as Relationship} /> : <><b>{c.table}</b> {c.description}</>}
                <span className="quiet"> {c.reason}</span></span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function sumUp(claims: { state: string }[], missed: number, thing: string): string {
  const n = (state: string) => claims.filter((c) => c.state === state).length;
  if (!claims.length && !missed) return `No ${thing}s claimed and none missed.`;
  const parts = [`${n("right")} right`, `${n("wrong")} wrong`, `${missed} missed`];
  if (n("allowed")) parts.push(`${n("allowed")} true but not planted, which don't count`);
  if (n("conditional")) parts.push(`${n("conditional")} true for some rows only, which don't count`);
  return `${plural(claims.length, thing)} claimed: ${parts.join(", ")}.`;
}

const Refers = ({ claim }: { claim: Relationship }) => (
  <><b>{claim.from}</b> refers to <b>{claim.to}</b>{claim.when && <> when <code>{claim.when}</code></>}</>
);

const Mark = ({ verdict }: { verdict: Verdict }) => <span className={`mark ${verdict}`}>{MARK[verdict]}</span>;

function Problem(props: { issue: Issue; verdict: Verdict; sql?: string; why: string }) {
  const { issue, verdict, sql, why } = props;
  return (
    <li>
      <Mark verdict={verdict} />{" "}
      <div>
        <b>{issue.table}</b> {issue.description}
        {issue.rows !== undefined && <span className="quiet"> {plural(issue.rows, "row")}</span>}
        {why && <span className="quiet"> {why}</span>}
        {sql && <details><summary>Query that shows them</summary><Sql text={sql} /></details>}
      </div>
    </li>
  );
}
