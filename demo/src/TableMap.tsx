import { type KeyboardEvent, useEffect, useMemo, useState } from "react";
import { type Verdict, columnOf, norm, tableOf } from "./data.ts";
import { BOX_HEIGHT, layout, route } from "./layout.ts";
import { useWidth } from "./useWidth.ts";

// The relationship map: a box per table, a line per claimed relationship.
// Drawn from report.json. Hover, tap or focus a table to see only its lines,
// and to read what they mean underneath.

export type LineState = Verdict | "missed" | "accepted" | "rejected" | "retracted";

export interface Line {
  from: string; // table.column
  to: string;
  /** The condition, for a claim about some rows only. */
  when?: string;
  /** Tells a claim apart from the same one made again after it was taken back. */
  id?: string;
  state: LineState;
  /** Lines the replay hasn't reached yet keep their place but aren't drawn. */
  hidden?: boolean;
  fresh?: boolean;
}

const MEANING: Record<LineState, string> = {
  right: "right",
  accepted: "accepted",
  wrong: "wrong",
  allowed: "true, not counted",
  conditional: "true for some rows, not counted",
  missed: "missed",
  rejected: "rejected",
  retracted: "taken back",
};

// A big schema is laid out at least this wide, and scrolls sideways where there
// is less room. Squeezed into a phone's width, 70 lines are a knot.
const BIG = 20; // tables
const BIG_WIDTH = 820;

interface Props {
  lines: Line[];
  /** Tables to draw even when no line touches them. */
  extra?: string[];
  title: string;
  /** still: a picture without interaction. */
  still?: boolean;
  className?: string;
}

export default function TableMap({ lines, extra = [], title, still = false, className = "" }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [picked, setPicked] = useState<string | null>(null);
  const [hovered, setHovered] = useState<string | null>(null);

  // table names can be spelled in two ways (AlbumId, album_id), so boxes go by norm()
  const names = useMemo(() => {
    const all = new Map<string, string>();
    const columns = lines.flatMap((l) => [tableOf(l.from), tableOf(l.to)]);
    for (const name of [...columns, ...extra]) if (!all.has(norm(name))) all.set(norm(name), name);
    return all;
  }, [lines, extra]);
  const ends = lines.map((l) => ({ from: norm(tableOf(l.from)), to: norm(tableOf(l.to)) }));

  const shape = ends.map((e) => `${e.from}>${e.to}`).join() + [...names.keys()].join();
  const plan = useMemo(() => {
    if (!width) return null;
    const show = (key: string) => names.get(key)!;
    const room = names.size > BIG ? Math.max(width, BIG_WIDTH) : width;
    return layout([...names.values()], ends.map((e) => ({ from: show(e.from), to: show(e.to) })), room);
    // shape stands for names and ends, which are new objects on every render
  }, [shape, width]);

  const sideways = plan !== null && plan.width > width + 1;

  // while a run is replayed, keep the newest line in sight, or at least where it starts
  const fresh = lines.findIndex((l) => l.fresh);
  const start = fresh < 0 ? "" : names.get(ends[fresh].from)!;
  const end = fresh < 0 ? "" : names.get(ends[fresh].to)!;
  useEffect(() => {
    if (!start || !plan || !sideways) return;
    const [a, b] = [start, end].map((name) => plan.boxes.get(name)!).map((box) => box.x + box.width / 2);
    const middle = Math.abs(a - b) < width - 100 ? (a + b) / 2 : a;
    ref.current!.scrollLeft = middle - width / 2;
  }, [start, end, plan, sideways]);

  const active = still ? null : hovered ?? picked;
  const seen = new Map<string, number>();
  const order = plan ? [...plan.boxes.values()] : [];

  const onKey = (event: KeyboardEvent, index: number) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (event.key === "Enter" || event.key === " ") {
      setPicked(picked === order[index].name ? null : order[index].name);
    } else if (event.key === "Escape") {
      setPicked(null);
    } else if (step) {
      const next = order[(index + step + order.length) % order.length].name;
      setPicked(next);
      const boxes = (event.currentTarget as SVGElement).parentElement!.children;
      (boxes[(index + step + order.length) % order.length] as SVGElement).focus();
    } else return;
    event.preventDefault();
    event.stopPropagation(); // the replay listens for the same keys
  };

  const states = [...new Set(lines.filter((l) => !l.hidden).map((l) => l.state))];
  const touches = (i: number) => active !== null && (ends[i].from === norm(active) || ends[i].to === norm(active));

  return (
    <div className={`map ${still ? "still" : ""} ${className}`}>
      <div className={sideways ? "map-scroll sideways" : "map-scroll"} ref={ref}>
        {plan && (
          <svg viewBox={`0 0 ${plan.width} ${plan.height}`} role={still ? "img" : "group"} aria-label={title}
               {...(still ? {} : { width: plan.width, height: plan.height })}>
            <defs>
              {["right", "wrong", "muted"].map((color) => (
                <marker key={color} id={`tip-${color}`} viewBox="0 0 8 8" refX="7.5" refY="4"
                        markerWidth="7" markerHeight="7" orient="auto-start-reverse" markerUnits="userSpaceOnUse">
                  <path d="M0,0.5 L8,4 L0,7.5 z" className={`tip ${color}`} />
                </marker>
              ))}
            </defs>
            <g className={active ? "lines some" : "lines"}>
              {lines.map((line, i) => {
                const { from, to } = ends[i];
                const a = plan.boxes.get(names.get(from)!)!;
                const b = plan.boxes.get(names.get(to)!)!;
                const key = [from, to].sort().join();
                const nth = seen.get(key) ?? 0;
                seen.set(key, nth + 1);
                const shift = nth === 0 ? 0 : (nth % 2 ? 1 : -1) * Math.ceil(nth / 2) * 5;
                const color = line.state === "right" || line.state === "accepted" ? "right"
                  : line.state === "wrong" || line.state === "rejected" ? "wrong" : "muted";
                return (
                  <path key={nameOf(line)}
                        className={`line ${line.state} ${line.hidden ? "hidden" : ""} ${line.fresh ? "fresh" : ""} ${touches(i) ? "lit" : ""}`}
                        style={{ ["--i" as string]: i / lines.length }}
                        d={route(a, b, plan.columns, plan.crossings[i], shift)} markerEnd={`url(#tip-${color})`} />
                );
              })}
            </g>
            <g>
              {order.map((box, i) => {
                const near = active === null || box.name === active ||
                  ends.some((e, k) => touches(k) && !lines[k].hidden && (names.get(e.from) === box.name || names.get(e.to) === box.name));
                const props = still ? {} : {
                  role: "button", tabIndex: box.name === (picked ?? order[0].name) ? 0 : -1,
                  "aria-label": `Table ${box.name}`, "aria-pressed": picked === box.name,
                  onClick: () => setPicked(picked === box.name ? null : box.name),
                  onPointerEnter: (e: { pointerType: string }) => e.pointerType === "mouse" && setHovered(box.name),
                  onPointerLeave: () => setHovered(null),
                  onKeyDown: (e: KeyboardEvent) => onKey(e, i),
                };
                return (
                  <g key={box.name} className={`box ${near ? "" : "far"} ${box.name === active ? "on" : ""}`} {...props}>
                    <rect x={box.x} y={box.y} width={box.width} height={BOX_HEIGHT} rx="3" />
                    <text x={box.x + box.width / 2} y={box.y + BOX_HEIGHT / 2} dy="0.35em">{box.name}</text>
                  </g>
                );
              })}
            </g>
          </svg>
        )}
      </div>
      {!still && (
        <>
          <ul className="legend">
            {states.map((state) => (
              <li key={state}>
                <svg width="26" height="8" aria-hidden="true"><path d="M1,4 H25" className={`line ${state}`} /></svg>
                {MEANING[state]}
              </li>
            ))}
          </ul>
          <Reading table={active} lines={lines} sideways={sideways} />
        </>
      )}
    </div>
  );
}

/** Two lines can join the same columns, each with its own condition. */
const nameOf = (l: Line) => [l.from, l.to, l.when, l.id, l.state].join(">");

/** The lines of one table in words. */
function Reading({ table, lines, sideways }: { table: string | null; lines: Line[]; sideways: boolean }) {
  const mine = table === null ? [] : lines.filter(
    (l) => !l.hidden && [tableOf(l.from), tableOf(l.to)].some((t) => norm(t) === norm(table)));
  return (
    <div className="reading" aria-live="polite">
      {table === null ? <p>Arrows point from the table that refers to the table it refers to. Pick a table to read its lines.{sideways && " The map scrolls sideways."}</p> : (
        <>
          <p><strong>{table}</strong>{mine.length === 0 && " has no relationship here."}</p>
          <ul>
            {mine.map((l) => (
              <li key={nameOf(l)} className={l.state}>
                {norm(tableOf(l.from)) === norm(table)
                  ? <>its <b>{columnOf(l.from)}</b> refers to <b>{l.to}</b></>
                  : <><b>{l.from}</b> refers to its <b>{columnOf(l.to)}</b></>}
                {l.when && <> when <code>{l.when}</code></>}
                {l.state !== "right" && l.state !== "accepted" && <span className="flag">{MEANING[l.state]}</span>}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
