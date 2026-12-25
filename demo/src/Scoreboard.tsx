import { aboutDatabase, aboutSystem, inDevelopment, modelName, sortDatabases } from "./about.ts";
import { type Summary, label, sortRows } from "./data.ts";
import { allRuns, f1, plural } from "./format.ts";

// Every system against every database, one Verified F1 per cell. The darker a
// cell, the higher the score. Picking a cell opens that run further down.

const range = (r: Summary) =>
  inDevelopment(r) ? plural(r.runs, "development run") :
  r.runs === 1 ? "1 run" :
  f1(r.f1_min) === f1(r.f1_max) ? `in ${allRuns(r.runs)}` : `${f1(r.f1_min)} to ${f1(r.f1_max)}`;

export default function Scoreboard(props: {
  rows: Summary[];
  picked: Summary;
  onPick: (row: Summary) => void;
}) {
  const datasets = sortDatabases(props.rows.map((r) => r.dataset));
  const systems = [...new Map(sortRows(props.rows).map((r) => [label(r), r])).values()];

  return (
    <>
    <div className="scroll" tabIndex={0} role="region" aria-label="Scoreboard">
      <table className="board">
        <thead>
          <tr>
            <td />
            {datasets.map((d) => (
              <th key={d} scope="col">{aboutDatabase(d).title}<span className="raw">{d}</span></th>
            ))}
          </tr>
        </thead>
        <tbody>
          {systems.map((system) => (
            <tr key={label(system)}>
              <th scope="row">
                {aboutSystem(system.system, system.model !== null).title}
                <span className="raw">{system.model ? modelName(system.model) : "no AI model"}</span>
              </th>
              {datasets.map((d) => {
                const row = props.rows.find((r) => r.dataset === d && label(r) === label(system));
                if (!row) return <td key={d} className="none"><span title="Not run">not run</span></td>;
                const on = row === props.picked;
                const looks = `score ${on ? "on" : ""} ${inDevelopment(row) ? "trial" : ""}`;
                return (
                  <td key={d}>
                    <button className={looks} aria-pressed={on} style={{ ["--score" as string]: `${row.f1 * 100}%` }}
                            onClick={() => props.onPick(row)}>
                      {f1(row.f1)}
                      {row.model && <small>{range(row)}</small>}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    <p className="small quiet">
      Verified F1, from 0 to 1. For a system run several times it is the mean, with the lowest and
      highest run below it. Pick a score to open the runs behind it.
      {props.rows.some(inDevelopment) && " A development run, without color, is on the database that the version was improved on, so it doesn't count as a result."}
    </p>
    <dl className="systems">
      {[...new Map(systems.map((s) => [s.system, aboutSystem(s.system, s.model !== null)])).values()].map((s) => (
        <div key={s.title}><dt>{s.title}</dt><dd>{s.text}</dd></div>
      ))}
    </dl>
    </>
  );
}
