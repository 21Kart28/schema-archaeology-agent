import { useEffect, useState } from "react";
import { Summary, foundShare, label } from "./data";

// The dig grid: one row per thing that was planted, one column per system.
// A filled square means the system found it. With several runs, the fill
// shows in how many of them.

interface Column {
  system: Summary;
  share: Map<string, number>;
}

const PLAIN: Record<string, string> = {
  name_heuristic: "Name matching",
  profiler: "Profiler",
  names_only: "Model, names only",
  single_shot: "Model, one prompt",
  agent: "Agent",
  hybrid: "Profiler + agent",
};

export default function Grid(props: {
  systems: Summary[];
  picked: string | null;
  onPick: (label: string) => void;
}) {
  const [columns, setColumns] = useState<Column[]>([]);
  const [items, setItems] = useState<{ name: string; kind: string }[]>([]);

  useEffect(() => {
    let current = true;
    Promise.all(props.systems.map(foundShare)).then((all) => {
      if (!current) return;
      setColumns(all.map((found, i) => ({ system: props.systems[i], share: found.share })));
      const first = all[0];
      setItems(first ? first.items.map((name) => ({ name, kind: first.kinds.get(name)! })) : []);
    });
    return () => { current = false; };
  }, [props.systems]);

  const section = (kind: string, title: string) => {
    const mine = items.filter((item) => item.kind === kind);
    return (
      <>
        <tr className="band"><th colSpan={columns.length + 1}>{title} ({mine.length} planted)</th></tr>
        {mine.map((item) => (
          <tr key={item.name}>
            <th scope="row" className="item">{item.name}</th>
            {columns.map((col) => {
              const share = col.share.get(item.name) ?? 0;
              const runs = col.system.runs;
              const text = share === 0 ? "missed" : runs > 1
                ? `found in ${Math.round(share * runs)} of ${runs} runs` : "found";
              return (
                <td key={label(col.system)} title={text} aria-label={text}>
                  <span className="cell" style={{ ["--fill" as string]: share }} />
                </td>
              );
            })}
          </tr>
        ))}
      </>
    );
  };

  return (
    <div className="grid-wrap">
      <table className="grid">
        <thead>
          <tr>
            <td />
            {columns.map(({ system }) => {
              const on = label(system) === props.picked;
              return (
                <th key={label(system)} scope="col">
                  <button className={on ? "system on" : "system"} aria-pressed={on}
                          onClick={() => props.onPick(label(system))}>
                    <span className="system-name">{PLAIN[system.system] ?? system.system}</span>
                    {system.model && <span className="model">{system.model.replace("claude-", "")}</span>}
                    <span className="f1">{system.f1.toFixed(2)}</span>
                    <span className="f1-label">
                      Verified F1
                      {system.runs > 1 && `, ${system.f1_min.toFixed(2)} to ${system.f1_max.toFixed(2)} over ${system.runs} runs`}
                    </span>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {section("relationship", "Relationships")}
          {section("issue", "Data problems")}
          <tr className="band"><th colSpan={columns.length + 1}>Claims that were wrong</th></tr>
          <tr>
            <th scope="row" className="item">False claims per run</th>
            {columns.map(({ system }) => (
              <td key={label(system)} className={system.false_claims ? "count bad" : "count"}>
                {system.false_claims.toFixed(system.runs > 1 ? 1 : 0)}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row" className="item">Stopped by the verifier per run</th>
            {columns.map(({ system }) => (
              <td key={label(system)} className="count">{system.rejected.toFixed(system.runs > 1 ? 1 : 0)}</td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}
