import assert from "node:assert/strict";
import { test } from "node:test";
import { comparisons, overlap, overlapText } from "./versions.ts";

const row = (system: string, f1_runs: number[], false_runs: number[], model = "claude-sonnet-5-6", dataset = "fresh") =>
  ({ dataset, system, model, runs: f1_runs.length, f1_runs, false_runs }) as unknown as Parameters<typeof comparisons>[0][number];

test("compares the versions only on fresh, and only when both ran", () => {
  const one = row("agent", [0.9, 0.91, 0.92], [6, 1, 5]);
  assert.deepEqual(comparisons([one]), []);
  assert.deepEqual(comparisons([row("agent", [1], [0], "claude-sonnet-5-6", "merged"), row("agent_v2", [1], [0], "claude-sonnet-5-6", "merged")]), []);
  const say = (two: ReturnType<typeof row>) => overlapText(comparisons([one, two])[0]);
  assert.equal(say(row("agent_v2", [0.93, 0.95, 0.94], [0, 1, 0])), "Verified F1: no overlap between the runs. False claims: the runs overlap.");
  assert.equal(say(row("agent_v2", [0.8, 0.85, 0.7], [7, 9, 8])), "Verified F1: no overlap between the runs. False claims: no overlap between the runs.");
  assert.match(say(row("agent_v2", [0.95], [0])), /^The plan asks for 3 runs of each version, and one has 1\. That is too few/);
});

test("a tie between the nearest runs is an overlap", () => {
  assert.equal(overlap([6, 1, 5], [0, 1, 0]), true);
  assert.equal(overlap([6, 2, 5], [0, 1, 0]), false);
});
