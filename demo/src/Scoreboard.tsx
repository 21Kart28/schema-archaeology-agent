import { aboutDatabase, aboutSystem, modelName, sortDatabases } from "./about.ts";
import { type Summary, label, sortRows } from "./data.ts";
import { f1 } from "./format.ts";

// Every system against every database, one Verified F1 per cell. The darker a
// cell, the higher the score. Picking a cell opens that run further down.

const range = (r: Summary) =>
  f1(r.f1_min) === f1(r.f1_max) ? `in all ${r.runs} runs` : `${f1(r.f1_min)} to ${f1(r.f1_max)}`;

export default function Scoreboard(props: {
  rows: Summary[];
  picked: Summary;
  onPick: (row: Summary) => void;
}) {
  const datasets = sortDatabases(props.rows.map((r) => r.dataset));
  const systems = [...new Map(sortRows(props.rows).map((r) => [label(r), r])).values()];

  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Scoreboard">
      <table className="board">
        <caption>
          Verified F1, from 0 to 1. For a system run several times it is the mean, with the lowest and
          highest run below it. Pick a score to open the runs behind it.
        </caption>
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
                return (
                  <td key={d}>
                    <button className={on ? "score on" : "score"} aria-pressed={on} style={{ ["--score" as string]: `${row.f1 * 100}%` }}
                            onClick={() => props.onPick(row)}>
                      {f1(row.f1)}
                      {row.runs > 1 && <small>{range(row)}</small>}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
