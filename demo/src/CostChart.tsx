import { useState } from "react";
import { aboutSystem, inDevelopment, modelName } from "./about.ts";
import { type Summary, fullName, label } from "./data.ts";
import { dollars, f1 } from "./format.ts";
import { useWidth } from "./useWidth.ts";

// Quality against cost on one database: a point per system and model, with a
// vertical bar for the lowest and highest run. Color says which model, shape
// says which system. Systems with no model cost nothing and sit on the $0 line,
// which is set apart because a log scale has no zero.

const HEIGHT = 360;
const TOP = 16;
const BOTTOM = 48;
const LEFT = 44;
const ZERO = 34; // width of the $0 strip
const LOG_FROM = 8; // use a log scale when the dearest run costs this many times the cheapest

const family = (model: string | null) => (model ? model.match(/opus|sonnet|haiku/)?.[0] ?? "other" : "no-model");

/** One shape per system, drawn around 0,0. */
const SHAPES: Record<string, string> = {
  agent: "M-6,0 a6,6 0 1,0 12,0 a6,6 0 1,0 -12,0",
  agent_v2: "M0,7 L6.8,-5.5 L-6.8,-5.5 z",
  agent_notes: "M-7,-3 h14 v6 h-14 z",
  hybrid: "M0,-7.5 L7.5,0 L0,7.5 L-7.5,0 z",
  agent_unverified: "M-6,-6 L6,6 M6,-6 L-6,6",
  single_shot: "M-5.5,-5.5 h11 v11 h-11 z",
  names_only: "M0,-7 L6.8,5.5 L-6.8,5.5 z",
};
const NO_MODEL = "M-5,0 a5,5 0 1,0 10,0 a5,5 0 1,0 -10,0"; // drawn as a ring
const shape = (r: Summary) => (r.model ? SHAPES[r.system] ?? SHAPES.agent : NO_MODEL);
const outlined = (r: Summary) => (!r.model || r.system === "agent_unverified" ? "mark stroke" : "mark");

/** 1, 2, 5, 10, 20, 50 ... cents, whichever fall inside the range. */
function ticks(low: number, high: number, log: boolean): number[] {
  if (!log) {
    const step = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10].find((s) => high / s <= 5) ?? 20;
    return Array.from({ length: Math.floor(high / step + 1e-9) }, (_, i) => (i + 1) * step);
  }
  const all: number[] = [];
  for (let power = -4; power < 3; power++) for (const n of [1, 2, 5]) all.push(n * 10 ** power);
  const inside = all.filter((t) => t >= low * 0.99 && t <= high * 1.01);
  return inside.length > 5 ? inside.filter((t) => /^[1]/.test(t.toExponential())) : inside;
}

const money = (usd: number) => (usd < 0.01 ? `$${+usd.toPrecision(2)}` : usd < 1 ? `$${usd.toFixed(2)}` : `$${+usd.toFixed(2)}`);

export default function CostChart(props: {
  rows: Summary[];
  picked: Summary;
  onPick: (row: Summary) => void;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<string | null>(null);

  const paid = props.rows.filter((r) => r.usd > 0);
  const cheapest = Math.min(...paid.map((r) => r.usd));
  const dearest = Math.max(...paid.map((r) => r.usd));
  const log = paid.length > 1 && dearest / cheapest > LOG_FROM;
  const low = cheapest / 1.6, high = dearest * (log ? 1.8 : 1.25);

  const right = Math.max(width - 16, LEFT + ZERO + 40);
  const start = LEFT + ZERO + 26; // where the paid part of the axis begins
  const zeroX = LEFT + ZERO / 2;
  const x = (usd: number) => {
    if (usd === 0) return paid.length ? zeroX : (LEFT + right) / 2;
    const share = log ? Math.log(usd / low) / Math.log(high / low) : usd / high;
    return start + share * (right - start);
  };
  const lowest = Math.min(...props.rows.map((r) => r.f1_min));
  const floor = Math.max(0, Math.floor((lowest - 0.05) * 10) / 10);
  const y = (score: number) => TOP + ((1 - score) / (1 - floor)) * (HEIGHT - TOP - BOTTOM);
  const lines = Array.from({ length: 11 }, (_, i) => i / 10)
    .filter((v) => v >= floor - 1e-9 && (1 - floor < 0.55 || Math.round(v * 10) % 2 === 0));

  const points = props.rows.map((row) => ({ row, x: x(row.usd), y: y(row.f1) }));
  const labels = width ? placeLabels([...points].sort((a, b) => Number(b.row === props.picked) - Number(a.row === props.picked)), right, y) : new Map<string, Spot>();
  const shown = props.rows.find((r) => label(r) === hover);

  return (
    <figure className="chart">
      <div ref={ref} className="chart-area" style={{ height: HEIGHT }}>
        {width > 0 && (
          <svg width={width} height={HEIGHT} role="group" aria-label="Verified F1 against dollars per run">
            {lines.map((v) => (
              <g key={v} className="gridline">
                <path d={`M${LEFT},${y(v)} H${right}`} />
                <text x={LEFT - 8} y={y(v)} dy="0.35em" textAnchor="end">{v.toFixed(1)}</text>
              </g>
            ))}
            <g className="axis">
              {paid.length > 0 && <rect x={LEFT} y={TOP} width={ZERO} height={HEIGHT - TOP - BOTTOM} />}
              <text x={x(0)} y={HEIGHT - BOTTOM + 18} textAnchor="middle">$0</text>
              {paid.length > 0 && ticks(low, high, log).map((t) => (
                <g key={t}>
                  <path d={`M${x(t)},${HEIGHT - BOTTOM} v4`} />
                  <text x={x(t)} y={HEIGHT - BOTTOM + 18} textAnchor="middle">{money(t)}</text>
                </g>
              ))}
              <text x={right} y={HEIGHT - 8} textAnchor="end" className="name">
                Dollars per run{log ? ", log scale" : ""}
              </text>
            </g>
            {points.map(({ row, x: px, y: py }) => {
              const id = label(row);
              const spot = labels.get(id);
              const on = row === props.picked;
              return (
                <g key={id} className={`point ${family(row.model)} ${on ? "on" : ""} ${hover === id ? "hover" : ""}`}
                   role="button" tabIndex={0} aria-pressed={on}
                   aria-label={`${fullName(row)}: Verified F1 ${f1(row.f1)}, ${dollars(row.usd)} per run`}
                   onClick={() => props.onPick(row)}
                   onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); props.onPick(row); } }}
                   onPointerEnter={() => setHover(id)} onPointerLeave={() => setHover(null)}
                   onFocus={() => setHover(id)} onBlur={() => setHover(null)}>
                  {row.f1_max > row.f1_min && (
                    <path className="range" d={`M${px},${y(row.f1_min)} V${y(row.f1_max)} M${px - 4},${y(row.f1_min)} h8 M${px - 4},${y(row.f1_max)} h8`} />
                  )}
                  <path className={outlined(row)} d={shape(row)} transform={`translate(${px},${py})`} />
                  {spot && <text x={spot.x} y={spot.y} dy="0.35em" textAnchor={spot.anchor}>{fullName(row)}</text>}
                  <circle className="hit" cx={px} cy={py} r="16" />
                </g>
              );
            })}
          </svg>
        )}
        {shown && (
          <div className="tip-box" style={tipPlace(x(shown.usd), y(shown.f1), width)}>
            <strong>{f1(shown.f1)}</strong> {dollars(shown.usd)} per run<br />
            {fullName(shown)}{inDevelopment(shown) && " (development run)"}
            {shown.runs > 1 && <><br />{shown.runs} runs, {f1(shown.f1_min)} to {f1(shown.f1_max)}</>}
          </div>
        )}
      </div>
      <figcaption>
        Up is better, left is cheaper. {props.rows.some((r) => r.runs > 1) && "The bars show the lowest and highest run. "}
        <Key rows={props.rows} />
      </figcaption>
    </figure>
  );
}

function tipPlace(x: number, y: number, width: number) {
  return x > width / 2 ? { right: width - x + 14, top: y - 10 } : { left: x + 14, top: y - 10 };
}

/** What the colors and shapes stand for. Only the ones in use. */
function Key({ rows }: { rows: Summary[] }) {
  const models = [...new Map(rows.map((r) => [family(r.model), r])).values()];
  const systems = [...new Map(rows.filter((r) => r.model).map((r) => [r.system, r])).values()];
  if (systems.length === 0) return null;
  return (
    <span className="key">
      {models.map((r) => (
        <span key={family(r.model)}><i className={`swatch ${family(r.model)}`} />{r.model ? modelName(r.model) : "no AI model, $0"}</span>
      ))}
      {systems.map((r) => (
        <span key={r.system}>
          <svg width="16" height="16" viewBox="-9 -9 18 18" aria-hidden="true">
            <path className={outlined(r)} d={shape(r)} />
          </svg>
          {aboutSystem(r.system, true).title}
        </span>
      ))}
    </span>
  );
}

interface Spot { x: number; y: number; anchor: "start" | "middle" | "end" }

/** Puts a name next to each point where it fits, trying a few places. A name
 *  that would land on something else is left out. The tooltip and table have it.
 *  The first points get the best places, so the picked one comes first. */
function placeLabels(points: { row: Summary; x: number; y: number }[], right: number, y: (v: number) => number) {
  const taken = points.map((p) => ({ x1: p.x - 9, x2: p.x + 9, y1: Math.min(p.y - 9, y(p.row.f1_max)), y2: Math.max(p.y + 9, y(p.row.f1_min)) }));
  const spots = new Map<string, Spot>();
  for (const p of points) {
    const wide = fullName(p.row).length * 6.6;
    for (const [dx, dy] of [[13, 0], [-13, 0], [13, -13], [13, 13], [-13, -13], [-13, 13], [0, -20], [0, 20], [13, 24], [-13, 24]]) {
      const x1 = dx > 0 ? p.x + dx : dx < 0 ? p.x + dx - wide : p.x - wide / 2;
      const area = { x1, x2: x1 + wide, y1: p.y + dy - 8, y2: p.y + dy + 8 };
      const free = area.x1 > LEFT && area.x2 < right + 14 && area.y1 > 2 && area.y2 < HEIGHT - BOTTOM &&
        taken.every((t) => area.x2 < t.x1 || area.x1 > t.x2 || area.y2 < t.y1 || area.y1 > t.y2);
      if (free) {
        taken.push(area);
        spots.set(label(p.row), { x: p.x + dx, y: p.y + dy, anchor: dx > 0 ? "start" : dx < 0 ? "end" : "middle" });
        break;
      }
    }
  }
  return spots;
}
