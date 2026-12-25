import { useEffect, useState } from "react";
import { type Score, type Summary, fullName, label, loadScore, norm } from "./data.ts";
import { plural } from "./format.ts";

// One row per thing in the answer key, one column per system. A filled square
// means the system found it. With several runs, the fill shows in how many.

interface Column {
  system: Summary;
  /** Item -> the share of this system's runs that found it, 0 to 1. */
  share: Map<string, number>;
}

interface Item { id: string; name: string; kind: "relationships" | "issues" }

function tally(scores: Score[]): { items: Item[]; share: Map<string, number> } {
  const items = new Map<string, Item>();
  const share = new Map<string, number>();
  for (const score of scores) {
    for (const kind of ["relationships", "issues"] as const) {
      for (const name of [...score[kind].found, ...score[kind].missed]) items.set(norm(name), { id: norm(name), name, kind });
      for (const name of score[kind].found) share.set(norm(name), (share.get(norm(name)) ?? 0) + 1 / scores.length);
    }
  }
  return { items: [...items.values()], share };
}

export default function Items({ systems }: { systems: Summary[] }) {
  const [columns, setColumns] = useState<Column[] | null>(null);
  const [items, setItems] = useState<Item[]>([]);

  useEffect(() => {
    let current = true;
    const scoresOf = (s: Summary) =>
      Promise.all(s.run_ids.map((run) => loadScore(s, run)));
    Promise.all(systems.map(scoresOf)).then((all) => {
      if (!current) return;
      const tallies = all.map(tally);
      setColumns(tallies.map((t, i) => ({ system: systems[i], share: t.share })));
      setItems([...new Map(tallies.flatMap((t) => t.items).map((item) => [item.id, item])).values()]);
    }, () => current && setColumns([]));
    return () => { current = false; };
  }, [systems]);

  if (!columns) return <p className="quiet">Loading every run of this database</p>;
  if (!columns.length) return <p className="quiet">The score files didn't load. Reload the page to try again.</p>;

  return (
    <>
    <p className="small quiet">A full square was found in every run, a part-filled one in some of them, an empty one in none.</p>
    <div className="scroll" tabIndex={0} role="region" aria-label="Every item and who found it">
      <table className="items">
        <thead>
          <tr>
            <td />
            {columns.map(({ system }) => <th key={label(system)} scope="col">{fullName(system)}</th>)}
          </tr>
        </thead>
        {(["relationships", "issues"] as const).map((kind) => {
          const mine = items.filter((item) => item.kind === kind);
          return (
            <tbody key={kind}>
              <tr className="band">
                <th scope="colgroup" colSpan={columns.length + 1}>
                  {plural(mine.length, kind === "relationships" ? "relationship" : "planted problem")}
                </th>
              </tr>
              {mine.map((item) => (
                <tr key={item.id}>
                  <th scope="row">{item.name.replace(" -> ", " refers to ")}</th>
                  {columns.map(({ system, share }) => {
                    const part = share.get(item.id) ?? 0;
                    const text = part === 0 ? "missed" : system.runs > 1
                      ? `found in ${Math.round(part * system.runs)} of ${system.runs} runs` : "found";
                    return (
                      <td key={label(system)} title={text}>
                        <span className={part ? "cell found" : "cell"} style={{ ["--fill" as string]: `${part * 100}%` }} role="img" aria-label={text} />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          );
        })}
      </table>
    </div>
    </>
  );
}
