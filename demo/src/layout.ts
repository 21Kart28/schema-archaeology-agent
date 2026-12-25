// Places the tables of a relationship map. No drawing in here, only positions.
//
// Tables are put in layers: one that refers to nothing is in layer 0, one that
// refers to it is in layer 1, and so on. Reference tables end up at one side
// and the busy transaction tables at the other. Inside a layer, tables are
// ordered by the average place of their neighbours, repeated a few times,
// which untangles most of the crossing lines.
//
// On a wide screen the layers are columns. On a phone they are rows, and a
// layer that doesn't fit is broken over several rows.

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

export interface Layout {
  width: number;
  height: number;
  boxes: Map<string, Box>;
  /** Which way the layers run: columns (left to right) or rows (top to bottom). */
  columns: boolean;
}

export const BOX_HEIGHT = 26;
const GAP_Y = 14; // between boxes in a column
const GAP_X = 12; // between boxes in a row
const ROW_GAP = 40; // room for the lines between two rows
const MARGIN = 10;
const MIN_COLUMN_GAP = 64;
const BOW = 34; // how far a line between two tables of one column swings out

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
  const filled = layers.filter(Boolean);
  untangle(filled, links);
  const columns = available >= 640;
  return columns ? inColumns(filled, available) : inRows(filled, available);
}

function inColumns(layers: string[][], available: number): Layout {
  const widths = layers.map((layer) => Math.max(...layer.map(boxWidth)));
  const used = widths.reduce((a, b) => a + b, 0) + MARGIN + BOW;
  const gap = layers.length > 1 ? Math.max(MIN_COLUMN_GAP, (available - used) / (layers.length - 1)) : 0;
  const tallest = Math.max(...layers.map((layer) => layer.length));
  const height = tallest * (BOX_HEIGHT + GAP_Y) - GAP_Y + 2 * MARGIN + 10;
  const boxes = new Map<string, Box>();
  let x = MARGIN;
  layers.forEach((layer, i) => {
    // short layers spread out over the height instead of huddling in the middle
    const slot = (height - 2 * MARGIN) / layer.length;
    layer.forEach((name, j) => {
      const width = boxWidth(name);
      boxes.set(name, { name, x: x + (widths[i] - width) / 2, y: MARGIN + slot * (j + 0.5) - BOX_HEIGHT / 2, width });
    });
    x += widths[i] + gap;
  });
  return { width: Math.max(available, x - gap + BOW), height, boxes, columns: true };
}

function inRows(layers: string[][], available: number): Layout {
  const boxes = new Map<string, Box>();
  const room = available - 2 * MARGIN;
  let y = MARGIN + 6;
  for (const layer of layers) {
    let row: string[] = [];
    const rows = [row];
    let used = 0;
    for (const name of layer) {
      const width = boxWidth(name);
      if (row.length && used + width > room) {
        rows.push((row = []));
        used = 0;
      }
      row.push(name);
      used += width + GAP_X;
    }
    for (const names of rows) {
      const total = names.reduce((sum, n) => sum + boxWidth(n), 0);
      const gap = (room - total) / (names.length + 1);
      let x = MARGIN + gap;
      for (const name of names) {
        boxes.set(name, { name, x, y, width: boxWidth(name) });
        x += boxWidth(name) + gap;
      }
      y += BOX_HEIGHT + ROW_GAP;
    }
  }
  return { width: available, height: y - ROW_GAP + MARGIN, boxes, columns: false };
}

/** The line from the table that refers to the table it refers to. shift moves
 *  lines apart when several connect the same two tables. */
export function route(a: Box, b: Box, columns: boolean, shift: number): string {
  if (a === b) {
    // a table that refers to itself: a small loop over its top right corner
    const x = a.x + a.width;
    return `M${x - 16 - shift},${a.y} c0,-14 26,-14 26,2 c0,10 -4,11 -9,11`;
  }
  const middle = BOX_HEIGHT / 2;
  if (columns) {
    const y1 = a.y + middle + shift, y2 = b.y + middle + shift;
    const leftward = a.x >= b.x + b.width;
    const rightward = b.x >= a.x + a.width;
    if (leftward || rightward) {
      const x1 = leftward ? a.x : a.x + a.width;
      const x2 = leftward ? b.x + b.width : b.x;
      const bend = (x2 - x1) * 0.45;
      return `M${x1},${y1} C${x1 + bend},${y1} ${x2 - bend},${y2} ${x2},${y2}`;
    }
    // same column: bow out to the right
    const x1 = a.x + a.width, x2 = b.x + b.width, out = Math.max(x1, x2) + BOW;
    return `M${x1},${y1} C${out},${y1} ${out},${y2} ${x2},${y2}`;
  }
  const x1 = a.x + a.width / 2 + shift * 2, x2 = b.x + b.width / 2 + shift * 2;
  if (a.y === b.y) {
    const top = a.y - 24;
    return `M${x1},${a.y} C${x1},${top} ${x2},${top} ${x2},${b.y}`;
  }
  const up = a.y > b.y;
  const y1 = up ? a.y : a.y + BOX_HEIGHT;
  const y2 = up ? b.y + BOX_HEIGHT : b.y;
  const bend = (y2 - y1) * 0.5;
  return `M${x1},${y1} C${x1},${y1 + bend} ${x2},${y2 - bend} ${x2},${y2}`;
}
