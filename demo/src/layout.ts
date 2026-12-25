// Places the tables of a relationship map. No drawing in here, only positions.
//
// Tables are put in layers: one that refers to nothing is in layer 0, one that
// refers to it is in layer 1, and so on. Reference tables end up at one side
// and the busy transaction tables at the other. Inside a layer, tables are
// ordered by the average place of their neighbours, repeated a few times,
// which untangles most of the crossing lines.
//
// A line that skips layers gets a placeholder in each layer it crosses. It takes
// part in the ordering like a thin table, so the line runs between the boxes
// instead of behind them.
//
// On a wide screen the layers are columns. On a phone they are rows, a layer
// that doesn't fit is broken over several rows, and there is no space for
// placeholders.

export interface Link {
  from: string; // the table that refers
  to: string; // the table it refers to
}

export interface Box {
  name: string;
  x: number;
  y: number;
  width: number;
}

/** Where a line crosses a layer: it goes straight from the first point to the second. */
export type Crossing = [Point, Point];
interface Point { x: number; y: number }

export interface Layout {
  width: number;
  height: number;
  boxes: Map<string, Box>;
  /** For each link, its crossings on the way from the first table to the second. */
  crossings: Crossing[][];
  /** Which way the layers run: columns (left to right) or rows (top to bottom). */
  columns: boolean;
}

export const BOX_HEIGHT = 26;
const GAP_Y = 14; // between boxes in a column
const GAP_X = 12; // between boxes in a row
const ROW_GAP = 40; // room for the lines between two rows
const MARGIN = 10;
const MIN_COLUMN_GAP = 48;
const BOW = 34; // how far a line between two tables of one column swings out

const THIN = 0.4; // the share of a table's height that a placeholder gets in a column
const THIN_WIDTH = 8; // and its width in a row

/** Placeholders are named after their link and layer. The first character can't be in a table name. */
const placeholder = (link: number, layer: number) => `\n${link}:${layer}`;
const isPlaceholder = (name: string) => name[0] === "\n";

/** A safe guess at the width of a name in the map's font. */
export const boxWidth = (name: string) => Math.max(44, Math.ceil(name.length * 7.4) + 18);

/** The longest chain of references below each table. A cycle is cut where it is found. */
function layersOf(tables: string[], links: Link[]): Map<string, number> {
  const parents = new Map<string, string[]>(tables.map((t) => [t, []]));
  for (const { from, to } of links) if (from !== to) parents.get(from)?.push(to);
  const layer = new Map<string, number>();
  const open = new Set<string>();
  const visit = (table: string): number => {
    if (layer.has(table)) return layer.get(table)!;
    open.add(table);
    let depth = 0;
    for (const parent of parents.get(table)!) {
      if (!open.has(parent) && parents.has(parent)) depth = Math.max(depth, visit(parent) + 1);
    }
    open.delete(table);
    layer.set(table, depth);
    return depth;
  };
  tables.forEach(visit);
  return layer;
}

function untangle(layers: string[][], links: Link[]) {
  const neighbours = new Map<string, string[]>();
  for (const { from, to } of links) {
    if (from === to) continue;
    neighbours.set(from, [...(neighbours.get(from) ?? []), to]);
    neighbours.set(to, [...(neighbours.get(to) ?? []), from]);
  }
  for (let round = 0; round < 12; round++) {
    const place = new Map<string, number>();
    for (const layer of layers) layer.forEach((t, i) => place.set(t, (i + 0.5) / layer.length));
    const order = round % 2 ? [...layers].reverse() : layers;
    for (const layer of order) {
      const pull = new Map(layer.map((t) => {
        const near = (neighbours.get(t) ?? []).map((n) => place.get(n)!);
        return [t, near.length ? near.reduce((a, b) => a + b) / near.length : place.get(t)!];
      }));
      layer.sort((a, b) => pull.get(a)! - pull.get(b)!);
      layer.forEach((t, i) => place.set(t, (i + 0.5) / layer.length));
    }
  }
}

export function layout(tables: string[], links: Link[], available: number): Layout {
  const depth = layersOf(tables, links);
  const linked = new Set(links.flatMap((l) => [l.from, l.to]));
  const layers: string[][] = [];
  // tables nothing points at or from go to the last layer, out of the way
  const deepest = Math.max(0, ...depth.values());
  for (const table of tables) {
    const n = linked.has(table) ? depth.get(table)! : deepest;
    (layers[n] ??= []).push(table);
  }
  const columns = available >= 640;
  const chains: string[][] = links.map((link, i) => {
    const from = depth.get(link.from)!, to = depth.get(link.to)!;
    const between: string[] = [];
    if (available >= 480) {
      const way = from > to ? -1 : 1;
      for (let n = from + way; from !== to && n !== to; n += way) {
        layers[n].push(placeholder(i, n));
        between.push(placeholder(i, n));
      }
    }
    return [link.from, ...between, link.to];
  });
  untangle(layers, chains.flatMap((chain) => chain.slice(1).map((to, i) => ({ from: chain[i], to }))));

  const { boxes, ...size } = columns ? inColumns(layers, available) : inRows(layers, available);
  const crossings = chains.map((chain, i) => {
    const leftward = boxes.get(links[i].from)!.x > boxes.get(links[i].to)!.x;
    return chain.slice(1, -1).map((name): Crossing => {
      const b = boxes.get(name)!;
      if (columns) {
        const ends: Crossing = [{ x: b.x, y: b.y }, { x: b.x + b.width, y: b.y }];
        return leftward ? [ends[1], ends[0]] : ends;
      }
      const upward = depth.get(links[i].from)! > depth.get(links[i].to)!;
      const x = b.x + b.width / 2;
      const ends: Crossing = [{ x, y: b.y }, { x, y: b.y + BOX_HEIGHT }];
      return upward ? [ends[1], ends[0]] : ends;
    });
  });
  for (const name of boxes.keys()) if (isPlaceholder(name)) boxes.delete(name);
  return { ...size, boxes, crossings, columns };
}

type Placed = Pick<Layout, "width" | "height" | "boxes">;

function inColumns(layers: string[][], available: number): Placed {
  const widths = layers.map((layer) => Math.max(...layer.filter((n) => !isPlaceholder(n)).map(boxWidth)));
  const used = widths.reduce((a, b) => a + b, 0) + MARGIN + BOW;
  const gap = layers.length > 1 ? Math.max(MIN_COLUMN_GAP, (available - used) / (layers.length - 1)) : 0;
  const share = (name: string) => (isPlaceholder(name) ? THIN : 1);
  const sizes = layers.map((layer) => layer.reduce((sum, name) => sum + share(name), 0));
  const height = Math.max(...sizes) * (BOX_HEIGHT + GAP_Y) + 2 * MARGIN;
  const boxes = new Map<string, Box>();
  let x = MARGIN;
  layers.forEach((layer, i) => {
    // short layers spread out over the height instead of huddling in the middle
    const slot = (height - 2 * MARGIN) / sizes[i];
    let y = MARGIN;
    for (const name of layer) {
      const middle = y + (slot * share(name)) / 2;
      if (isPlaceholder(name)) boxes.set(name, { name, x, y: middle, width: widths[i] });
      else {
        const width = boxWidth(name);
        boxes.set(name, { name, x: x + (widths[i] - width) / 2, y: middle - BOX_HEIGHT / 2, width });
      }
      y += slot * share(name);
    }
    x += widths[i] + gap;
  });
  return { width: Math.max(available, x - gap + BOW), height, boxes };
}

function inRows(layers: string[][], available: number): Placed {
  const widthOf = (name: string) => (isPlaceholder(name) ? THIN_WIDTH : boxWidth(name));
  const boxes = new Map<string, Box>();
  const room = available - 2 * MARGIN;
  let y = MARGIN + 6;
  for (const layer of layers) {
    let row: string[] = [];
    const rows = [row];
    let used = 0;
    for (const name of layer) {
      const width = widthOf(name);
      if (row.length && used + width > room) {
        rows.push((row = []));
        used = 0;
      }
      row.push(name);
      used += width + GAP_X;
    }
    for (const names of rows) {
      const total = names.reduce((sum, n) => sum + widthOf(n), 0);
      const gap = (room - total) / (names.length + 1);
      let x = MARGIN + gap;
      for (const name of names) {
        boxes.set(name, { name, x, y, width: widthOf(name) });
        x += widthOf(name) + gap;
      }
      y += BOX_HEIGHT + ROW_GAP;
    }
  }
  return { width: available, height: y - ROW_GAP + MARGIN, boxes };
}

/** The line from the table that refers to the table it refers to. shift moves
 *  lines apart when several connect the same two tables. */
export function route(a: Box, b: Box, columns: boolean, crossings: Crossing[], shift: number): string {
  if (a === b) {
    // a table that refers to itself: a small loop over its top right corner
    const x = a.x + a.width;
    return `M${x - 16 - shift},${a.y} c0,-14 26,-14 26,2 c0,10 -4,11 -9,11`;
  }
  const middle = BOX_HEIGHT / 2;
  let start: Point, end: Point;
  if (columns) {
    const leftward = a.x >= b.x + b.width;
    start = { x: leftward ? a.x : a.x + a.width, y: a.y + middle + shift };
    end = { x: leftward || b.x < a.x + a.width ? b.x + b.width : b.x, y: b.y + middle + shift };
    if (!leftward && b.x < a.x + a.width) {
      // same column: bow out to the right
      const out = Math.max(start.x, end.x) + BOW;
      return `M${start.x},${start.y} C${out},${start.y} ${out},${end.y} ${end.x},${end.y}`;
    }
  } else {
    start = { x: a.x + a.width / 2 + shift * 2, y: a.y > b.y ? a.y : a.y + BOX_HEIGHT };
    end = { x: b.x + b.width / 2 + shift * 2, y: a.y > b.y ? b.y + BOX_HEIGHT : b.y };
    if (a.y === b.y) return `M${start.x},${a.y} C${start.x},${a.y - 24} ${end.x},${a.y - 24} ${end.x},${a.y}`;
  }
  // a curve from one layer to the next, and a straight piece across each layer
  const curve = (p: Point, q: Point) => {
    const bend = columns ? (q.x - p.x) * 0.45 : (q.y - p.y) * 0.5;
    return columns
      ? ` C${p.x + bend},${p.y} ${q.x - bend},${q.y} ${q.x},${q.y}`
      : ` C${p.x},${p.y + bend} ${q.x},${q.y - bend} ${q.x},${q.y}`;
  };
  let path = `M${start.x},${start.y}`;
  let from = start;
  for (const [into, outOf] of crossings) {
    path += `${curve(from, into)} L${outOf.x},${outOf.y}`;
    from = outOf;
  }
  return path + curve(from, end);
}
