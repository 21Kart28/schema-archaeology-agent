import assert from "node:assert/strict";
import { test } from "node:test";
import { comparisons } from "./versions.ts";

const HAIKU = "claude-haiku-5-5";
const row = (system: string, runs: number, model = HAIKU, dataset = "fresh") => ({
  dataset, system, model, runs,
  run_ids: Array.from({ length: runs }, (_, i) => i + 1),
  f1_runs: Array.from({ length: runs }, (_, i) => (i + 1) / 100),
  false_runs: Array.from({ length: runs }, (_, i) => i + 1),
}) as unknown as Parameters<typeof comparisons>[0][number];

test("compares the versions only on fresh, and only when both ran", () => {
  assert.deepEqual(comparisons([row("agent", 5)]), []);
  assert.deepEqual(comparisons([row("agent", 5, HAIKU, "merged"), row("agent_v2", 5, HAIKU, "merged")]), []);
  assert.equal(comparisons([row("agent", 5), row("agent_v2", 5)]).length, 1);
});

test("a test is shown only with all its runs, and only with its own", () => {
  const names = (one: number, two: number) => comparisons([row("agent", one), row("agent_v2", two)]).map((c) => c.name);
  assert.deepEqual(names(5, 4), []);
  assert.deepEqual(names(15, 14), ["first test"]);
  const [first, second] = comparisons([row("agent", 15), row("agent_v2", 15)]);
  assert.deepEqual(first.one.falseClaims, [1, 2, 3, 4, 5]);
  assert.deepEqual(second.two.falseClaims, [6, 7, 8, 9, 10, 11, 12, 13, 14, 15]);
});
