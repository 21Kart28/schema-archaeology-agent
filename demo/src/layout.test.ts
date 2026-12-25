import assert from "node:assert/strict";
import { test } from "node:test";
import { BOX_HEIGHT, type Link, layout } from "./layout.ts";

// 40 tables in a chain of layers with 60 or so links, two loops and one table on its own
const tables = Array.from({ length: 40 }, (_, i) => `TABLE_${i}`);
const links: Link[] = [];
for (let i = 1; i < 39; i++) {
  links.push({ from: tables[i], to: tables[Math.floor(i / 3)] });
  if (i % 2) links.push({ from: tables[i], to: tables[(i * 7) % i] });
}
links.push({ from: tables[0], to: tables[5] }, { from: tables[3], to: tables[3] });

for (const width of [320, 600, 1150]) {
  test(`no two boxes overlap and nothing leaves the picture at ${width} px`, () => {
    const plan = layout(tables, links, width);
    const boxes = [...plan.boxes.values()];
    assert.equal(boxes.length, 40);
    for (const a of boxes) {
      assert.ok(a.x >= 0 && a.x + a.width <= plan.width && a.y >= 0 && a.y + BOX_HEIGHT <= plan.height, a.name);
      for (const b of boxes) {
        const apart = a === b || a.x + a.width <= b.x || b.x + b.width <= a.x ||
          a.y + BOX_HEIGHT <= b.y || b.y + BOX_HEIGHT <= a.y;
        assert.ok(apart, `${a.name} and ${b.name}`);
      }
    }
  });
}

test("one table, or none, is fine", () => {
  assert.equal(layout(["a"], [], 400).boxes.size, 1);
  assert.equal(layout([], [], 400).boxes.size, 0);
});
