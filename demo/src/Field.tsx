import { useEffect, useState } from "react";
import { aboutDatabase } from "./about.ts";
import { type FieldRun, type FieldScore, fullName, label, loadField, loadFieldScore, sortRows } from "./data.ts";
import { plural } from "./format.ts";

// The two real databases. Their owners documented which column refers to which
// table, so those can be counted. For everything else there is no answer key,
// so this section shows no score and calls no claim right or wrong.

export default function Field() {
  const [rows, setRows] = useState<FieldRun[]>([]);
  // without the file the page is complete, just without this section
  useEffect(() => { loadField().then(setRows, () => {}); }, []);
  const datasets = [...new Set(rows.map((r) => r.dataset))].sort().reverse();
  if (datasets.length === 0) return null;
  return (
    <section className="page" id="field">
      <h2>On real data</h2>
      <p className="intro">
        The databases above were made or changed for this test. These two are public and nothing was
        planted in them. Their owners documented which column refers to which table, so that much can be
        counted. Nobody has an answer key for the rest, so there is no score here, and a claim that
        nobody has checked is only listed.
      </p>
      <div className="split">
        {datasets.map((d) => <Database key={d} name={d} runs={sortRows(rows.filter((r) => r.dataset === d))} />)}
      </div>
    </section>
  );
}

/** 9 when every run agrees, 7 to 9 when they don't. */
function range(runs: FieldRun[], value: (r: FieldRun) => number): string {
  const all = runs.map(value);
  const low = Math.min(...all), high = Math.max(...all);
  return low === high ? String(low) : `${low} to ${high}`;
}

function Database({ name, runs }: { name: string; runs: FieldRun[] }) {
  const [open, setOpen] = useState(false);
  const systems = [...new Set(runs.map(label))].map((l) => runs.filter((r) => label(r) === l));
  const about = aboutDatabase(name);
  const remembered = runs.filter((r) => r.system === "names_only");
  const turnedDown = runs.filter((r) => r.wrongly_rejected > 0).length;
  return (
    <div>
      <h3>{about.title}</h3>
      <p>{about.text}</p>
      <div className="scroll" tabIndex={0} role="region" aria-label={`Results on ${about.title}`}>
        <table className="facts">
          <thead>
            <tr>
              <td /><th scope="col">Documented links found, of {runs[0].documented}</th>
              <th scope="col">Other links claimed, unchecked</th><th scope="col">Problems claimed, unchecked</th>
            </tr>
          </thead>
          <tbody>
            {systems.map((mine) => (
              <tr key={label(mine[0])}>
                <th scope="row">{fullName(mine[0])}{mine[0].model && <span className="raw">{plural(mine.length, "run")}</span>}</th>
                <td>{range(mine, (r) => r.found)}</td>
                <td>{range(mine, (r) => r.to_check)}</td>
                <td>{range(mine, (r) => r.issues_to_check)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {remembered.some((r) => r.found > 0) && (
        <p className="small note">
          The database is public, so a model may know it. One that saw only the names of the tables
          still found {range(remembered, (r) => r.found)} of the {runs[0].documented} documented
          links. Finding them all is not proof of exploring well.
        </p>
      )}
      {turnedDown > 0 && (
        <p className="small note">
          In {turnedDown} of the {runs.length} runs here, a documented link was claimed and our own
          verifier turned it down. Those count as not found.
        </p>
      )}
      <details onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary>Read what a run claimed</summary>
        {open && <Claims runs={runs} />}
      </details>
    </div>
  );
}

function Claims({ runs }: { runs: FieldRun[] }) {
  const [picked, setPicked] = useState(0);
  const [score, setScore] = useState<FieldScore | null>(null);
  const [failed, setFailed] = useState(false);
  const run = runs[picked];
  useEffect(() => {
    let current = true;
    setScore(null);
    setFailed(false);
    loadFieldScore(run).then((s) => current && setScore(s), () => current && setFailed(true));
    return () => { current = false; };
  }, [run]);
  const unchecked = score ? [...score.to_check.map(refers), ...score.issues_to_check.map(oneRow)] : [];
  return (
    <>
      <div className="picker">
        <label>Run
          <select value={picked} onChange={(e) => setPicked(Number(e.target.value))}>
            {runs.map((r, i) => <option key={i} value={i}>{fullName(r)}{r.model && `, run ${r.run}`}</option>)}
          </select>
        </label>
      </div>
      {!score && <p className="quiet">{failed ? "This run didn't load. Pick another one, or reload the page." : "Loading this run"}</p>}
      {score && (
        <>
          {score.missed.length > 0 && <h4>Documented, not found</h4>}
          <ul className="claims">
            {score.missed.map((m) => (
              <li key={m}>{refers(m)}{score.wrongly_rejected.includes(m) && " (claimed, and our own verifier turned it down)"}</li>
            ))}
          </ul>
          <h4>Claimed, and not checked by anyone</h4>
          {unchecked.length === 0 && <p>Nothing.</p>}
          <ul className="claims">{unchecked.map((c) => <li key={c}>{c}</li>)}</ul>
        </>
      )}
    </>
  );
}

const refers = (claim: string) => claim.replace(" -> ", " refers to ");
const oneRow = (claim: string) => claim.replace(/\(1 rows\)$/, "(1 row)");
