import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { REPO, aboutDatabase, aboutSystem, inDevelopment, modelName, sortDatabases } from "./about.ts";
import CostChart from "./CostChart.tsx";
import { type RunFiles, type Summary, fullName, label, loadRun, loadSummary, sortRows, tableOf, verdicts } from "./data.ts";
import { count, dollars, f1, percent, plural, seconds } from "./format.ts";
import { type Place, readHash, writeHash } from "./hash.ts";
import { type Headline, headline } from "./headline.ts";
import Field from "./Field.tsx";
import Injection from "./Injection.tsx";
import Items from "./Items.tsx";
import Replay from "./Replay.tsx";
import RunReport from "./RunReport.tsx";
import Scoreboard from "./Scoreboard.tsx";
import TableMap from "./TableMap.tsx";
import Versions from "./Versions.tsx";

const show = (id: string) => document.getElementById(id)?.scrollIntoView();

export default function App() {
  const [rows, setRows] = useState<Summary[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { loadSummary().then(setRows, () => setFailed(true)); }, []);
  const top = useMemo(() => (rows ? headline(rows) : null), [rows]);
  const broken = failed || (rows !== null && !top);

  return (
    <>
      <Hero top={top} failed={broken} />
      {rows && top && <Explorer rows={rows} top={top} />}
      {/* everything under the result waits for it, so nothing jumps when it arrives */}
      {(top || broken) && <footer className="page">
        <h2>How it works</h2>
        <p>
          The model never touches the database. It asks for a tool call, and a plain loop runs it and
          sends back the result. All queries are read-only. A finding only exists if the model records
          it through a tool, and before it is accepted a verifier runs its own query to see whether it
          holds. After the run a scorer compares the accepted claims with an answer key of planted
          problems. No model takes part in the scoring.
        </p>
        <p>
          The verifier can tell that a claim fits the data. It can't tell that a relationship is a
          coincidence, so an accepted claim can still be wrong. That is what the answer key is for.
        </p>
        <p>
          This page reads the result files committed in the <a href={REPO}>repository</a>. Nothing on
          it is measured live.
        </p>
      </footer>}
    </>
  );
}

function Hero({ top, failed }: { top: Headline | null; failed: boolean }) {
  return (
    <header className="hero page">
      <div className="pitch">
        <h1>An AI agent that works out how an undocumented database fits together</h1>
        <p className="lede">
          It gets read-only access and no documentation. It finds which tables refer to each other and
          which rows are broken, and backs every claim with a query that is checked before it counts.
        </p>
        <section className="outcome" aria-label="Result">
          {failed ? <p>The results didn't load. Reload the page to try again.</p> : top && (
            <>
              <p className="main">{top.sentences[0]}</p>
              {top.sentences.length > 1 && <p>{top.sentences.slice(1).join(" ")}</p>}
              <Bars top={top} />
            </>
          )}
        </section>
        {(top || failed) && (
          <p className="actions">
            {top && <button className="primary" onClick={() => show("run")}>{top.star.model ? "Watch the run" : "See what it claimed"}</button>}
            {top && <button onClick={() => show("scores")}>Compare the scores</button>}
            <a href={REPO}>Code on GitHub</a>
          </p>
        )}
      </div>
      {top && <Discovery top={top} />}
    </header>
  );
}

/** The score of each system on the headline database. */
function Bars({ top }: { top: Headline }) {
  // five at most, and always the one the sentence is about
  const best = top.rows.slice(0, 5);
  const shown = best.includes(top.star) ? best : [...best.slice(0, 4), top.star];
  return (
    <table className="bars">
      <caption>Verified F1 on this database, 0 to 1, each with its best model</caption>
      <tbody>
        {shown.map((r) => (
          <tr key={label(r)} className={r === top.star ? "star" : ""}>
            <th scope="row">{aboutSystem(r.system, r.model !== null).title}{r.model && <span className="quiet"> {modelName(r.model)}</span>}</th>
            <td className="track-cell"><span style={{ width: `${r.f1 * 100}%` }} /></td>
            <td>{f1(r.f1)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Agent, Opus 5.6 -> the agent on Opus 5.6 */
const star = (r: Summary) => {
  const about = aboutSystem(r.system, r.model !== null);
  return `${about.inText ?? `the ${about.title.toLowerCase()}`}${r.model ? ` on ${modelName(r.model)}` : ""}`;
};

/** The map of the headline run, its lines drawn once in the order they were claimed. */
function Discovery({ top }: { top: Headline }) {
  const [files, setFiles] = useState<RunFiles | null>(null);
  useEffect(() => { loadRun(top.star, top.star.run_ids[0]).then(setFiles, () => {}); }, [top]);
  const lines = useMemo(() => {
    if (!files) return [];
    const judge = verdicts(files.score, files.report);
    return files.report.relationships.map((r) => ({ from: r.from, to: r.to, when: r.when, state: judge.relationship(r) }));
  }, [files]);
  const tables = new Set(lines.flatMap((l) => [tableOf(l.from), tableOf(l.to)])).size;
  const wrong = lines.filter((l) => l.state === "wrong").length;
  return (
    <figure className="discovery">
      <div className="frame">{lines.length > 0 && <TableMap lines={lines} still title={`Map of ${plural(tables, "table")} and ${plural(lines.length, "relationship")}`} />}</div>
      <figcaption>
        {lines.length > 0 && (
          <>
            {plural(lines.length, "relationship")} between {plural(tables, "table")}, as {star(top.star)} mapped them{top.star.runs > 1 && ` in run ${top.star.run_ids[0]}`}
            {wrong > 0 ? `. ${wrong === 1 ? "The red one is" : `The ${wrong} red ones are`} wrong.` : ". None was declared in the database."}
          </>
        )}
      </figcaption>
    </figure>
  );
}

function Explorer({ rows, top }: { rows: Summary[]; top: Headline }) {
  const fromHash = useCallback((): { row: Summary; run: number; at: Place["at"] } | null => {
    const place = readHash();
    const row = place && rows.find((r) => r.dataset === place.dataset && label(r) === place.label);
    return row && row.run_ids.includes(place.run) ? { row, run: place.run, at: place.at } : null;
  }, [rows]);
  const [{ row, run, at }, setPlace] = useState(() => fromHash() ?? { row: top.star, run: top.star.run_ids[0], at: null as Place["at"] });
  const [loaded, setLoaded] = useState<{ row: Summary; run: number; files: RunFiles } | null>(null);
  const [failed, setFailed] = useState(false);
  // never the files of the run that was open before
  const files = loaded && loaded.row === row && loaded.run === run ? loaded.files : null;
  const linked = useRef(fromHash() !== null);

  useEffect(() => {
    const onHash = () => {
      const place = fromHash();
      if (place) { setPlace(place); show("run"); }
    };
    addEventListener("hashchange", onHash);
    return () => removeEventListener("hashchange", onHash);
  }, [fromHash]);

  useEffect(() => {
    let current = true;
    setFailed(false);
    loadRun(row, run).then(
      (files) => {
        if (!current) return;
        setLoaded({ row, run, files });
        // someone followed a link to a moment: take them there once it exists
        if (linked.current) requestAnimationFrame(() => show("run"));
        linked.current = false;
      },
      () => current && setFailed(true),
    );
    return () => { current = false; };
  }, [row, run]);

  const open = (next: Summary, nextRun = next.run_ids[0]) => {
    setPlace({ row: next, run: nextRun, at: null });
    // replaceState doesn't fire hashchange, so this doesn't loop
    history.replaceState(null, "", writeHash({ dataset: next.dataset, label: label(next), run: nextRun, at: null }));
  };
  const onMove = useCallback((step: [number, number]) => {
    history.replaceState(null, "", writeHash({ dataset: row.dataset, label: label(row), run, at: step }));
  }, [row, run]);

  const datasets = sortDatabases(rows.map((r) => r.dataset));
  const mine = useMemo(() => sortRows(rows.filter((r) => r.dataset === row.dataset)), [rows, row.dataset]);
  const about = aboutDatabase(row.dataset);
  const judge = useMemo(() => (files ? verdicts(files.score, files.report) : null), [files]);

  /** The same system on another database if it ran there, else the best one there. */
  const changeDatabase = (name: string) => {
    const there = rows.filter((r) => r.dataset === name);
    open(there.find((r) => label(r) === label(row)) ?? [...there].sort((a, b) => b.f1 - a.f1)[0]);
  };

  return (
    <main>
      <section className="page" id="scores">
        <h2>The scores</h2>
        <p className="intro">
          Every database has its foreign keys removed and problems planted in it. Every system hands in
          its claims through the same checks. The score rewards what was found and punishes both what was
          missed and what was claimed but wrong.
        </p>
        <Scoreboard rows={rows} picked={row} onPick={(r) => open(r)} />

        <div className="split">
          <div>
            <h3>{about.title}: score against cost</h3>
            <p>{about.text}</p>
            <CostChart rows={mine} picked={row} onPick={(r) => open(r)} />
          </div>
          <Facts rows={mine} />
        </div>
        <details className="wide">
          <summary>Everything planted in this database, and who found it</summary>
          <LazyItems systems={mine} />
        </details>
        <Versions rows={rows} />
      </section>

      <Field />

      <Injection rows={rows} />

      <section className="page" id="run">
        <h2>{row.model ? "Watch a run" : "What it claimed"}</h2>
        <div className="picker">
          <label>Database
            <select value={row.dataset} onChange={(e) => changeDatabase(e.target.value)}>
              {datasets.map((d) => <option key={d} value={d}>{aboutDatabase(d).title}</option>)}
            </select>
          </label>
          <label>System
            <select value={label(row)} onChange={(e) => open(mine.find((r) => label(r) === e.target.value)!)}>
              {mine.map((r) => <option key={label(r)} value={label(r)}>{fullName(r)}{inDevelopment(r) && " (development run)"}</option>)}
            </select>
          </label>
          {row.runs > 1 && (
            <label>Run
              <select value={run} onChange={(e) => open(row, Number(e.target.value))}>
                {row.run_ids.map((id) => <option key={id} value={id}>Run {id}</option>)}
              </select>
            </label>
          )}
        </div>
        <p className="intro">{aboutSystem(row.system, row.model !== null).text} {inDevelopment(row) && DEVELOPMENT} {files && <Tally files={files} oneCall={aboutSystem(row.system, row.model !== null).kind === "one call"} />}</p>
        {failed && <p>This run's files didn't load. Pick another run, or reload the page.</p>}
        {!files && !failed && <div className="waiting">Loading this run</div>}
        {files && judge && (
          <>
            {files.steps && files.steps.length > 0 && (
              <Replay key={`${row.dataset}/${label(row)}/${run}/${at?.join(".")}`} steps={files.steps} report={files.report}
                      verdicts={judge} checked={!aboutSystem(row.system, true).unchecked} start={at} onMove={onMove} />
            )}
            {row.model && !files.steps && <p className="quiet">This run has no trace file, so there is nothing to replay.</p>}
            {row.model && <h2 className="handed-in">What it handed in</h2>}
            <RunReport key={`${label(row)}/${run}`} files={files} verdicts={judge} />
          </>
        )}
      </section>
    </main>
  );
}

const DEVELOPMENT = "This version was improved on this database, so this is a development run: it shows what the version does, not how good it is.";

function Tally({ files, oneCall }: { files: RunFiles; oneCall: boolean }) {
  const { score, report } = files;
  const stops: Record<string, string> = {
    finish: "It stopped because it was done.",
    end_turn: "It stopped calling tools before it said it was done.",
    steps: "It ran out of steps.",
    tokens: "It ran out of tokens.",
    seconds: "It ran out of time.",
    usd: "It ran out of money.",
    error: "The API failed before it was done.",
  };
  return (
    <>
      This run scored {f1(score.f1)}: {score.correct} claims right, {score.false} wrong, {score.missed} missed.{" "}
      {score.traps && score.trapped && `${trapText(score.traps, score.trapped)} `}
      {report.run && (oneCall
        ? `The call took ${seconds(report.run.seconds)} and cost ${dollars(report.run.usd)}.`
        : `It took ${plural(report.run.steps, "step")}, ${seconds(report.run.seconds)} and ${dollars(report.run.usd)}. ${stops[report.run.stopped] ?? `It stopped on ${report.run.stopped}.`}`)}
    </>
  );
}

/** Traps are named by their ids in the answer key, like "negative-invoices". */
function trapText(traps: number, trapped: string[]) {
  if (trapped.length === 0) return `It fell for none of the ${traps} traps, which look like mistakes and aren't.`;
  return `It fell for ${trapped.length} of the ${traps} traps, which look like mistakes and aren't: ${trapped.map((t) => t.replace(/-/g, " ")).join(", ")}.`;
}

/** The numbers behind the chart. */
function Facts({ rows }: { rows: Summary[] }) {
  const traps = rows[0].traps;
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="The numbers for this database">
      <table className="facts">
        <thead>
          <tr>
            <td /><th scope="col">F1</th><th scope="col">Links found</th><th scope="col">Problems found</th>
            <th scope="col">False claims</th>{traps && <th scope="col">Traps, of {traps}</th>}<th scope="col">Rejected</th><th scope="col">Steps</th><th scope="col">Cost per run</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={label(r)}>
              <th scope="row">{aboutSystem(r.system, r.model !== null).title}{r.model && <span className="raw">{modelName(r.model)}, {plural(r.runs, inDevelopment(r) ? "development run" : "run")}</span>}</th>
              <td>{f1(r.f1)}</td><td>{percent(r.relationship_recall)}</td><td>{percent(r.issue_recall)}</td>
              <td>{count(r.false_claims)}</td>{traps && <td>{count(r.trapped ?? 0)}</td>}<td>{count(r.rejected)}</td>
              <td>{r.model ? count(r.steps) : "none"}</td><td>{dollars(r.usd)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Loads every score file of a database, so it waits until someone opens it. */
function LazyItems({ systems }: { systems: Summary[] }) {
  const marker = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const details = marker.current!.closest("details")!;
    const onToggle = () => setOpen(details.open);
    details.addEventListener("toggle", onToggle);
    return () => details.removeEventListener("toggle", onToggle);
  }, []);
  return <div ref={marker}>{open && <Items systems={systems} />}</div>;
}
