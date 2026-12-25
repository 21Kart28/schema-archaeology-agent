// npm test. Runs on Node's own test runner, no packages.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Summary } from "./data.ts";
import { headline } from "./headline.ts";

const row = (over: Partial<Summary>): Summary => ({
  dataset: "heldout", system: "profiler", model: null, runs: 1, run_ids: [1], f1: 0.71, f1_min: 0.71, f1_max: 0.71,
  f1_runs: [0.71], false_runs: [7], precision: 0.77, recall: 0.66, relationship_recall: 0.8, issue_recall: 0.47, false_claims: 7,
  rejected: 0, steps: 0, usd: 0, ...over,
});
const agent = (over: Partial<Summary> = {}) => row({
  system: "agent", model: "claude-opus-5-6", runs: 3, f1: 0.95, f1_min: 0.9, f1_max: 1,
  relationship_recall: 1, issue_recall: 0.933, false_claims: 0, usd: 0.435, ...over,
});
const names = row({ system: "name_heuristic", f1: 0.54, false_claims: 0 });
const say = (rows: Summary[]) => headline(rows)!.sentences.join(" ");

test("only systems with no model", () => {
  const text = say([names, row({})]);
  assert.match(text, /^The agent has no scored run yet\. The best system so far is the profiler, which uses no AI model\./);
  assert.match(text, /On a database invented for this test, which no model has seen, it found 80% .* 47% .* made 7 false claims\./);
  assert.match(text, /scores 0\.71 out of 1\./);
});

test("the agent wins", () => {
  const text = say([names, row({}), agent()]);
  assert.match(text, /the agent running on Opus 5\.6 found 100% .* 93% .* problems, on average, and made no false claims\./);
  assert.match(text, /It scores 0\.95 out of 1 \(0\.90 to 1\.00 over 3 runs\)\. The profiler, the best method with no AI model, scores 0\.71\./);
  assert.match(text, /A run costs about \$0\.43\.|A run costs about \$0\.44\./);
});

test("says when there was a single run, and when all runs agree", () => {
  assert.match(say([row({}), agent({ runs: 1, f1: 1, f1_min: 1 })]), /It scores 1\.00 out of 1 in its only run\./);
  assert.match(say([row({}), agent({ f1: 1, f1_min: 1 })]), /It scores 1\.00 out of 1 in all 3 runs\./);
});

test("the price of a single run isn't called typical", () => {
  assert.match(say([row({}), agent({ runs: 1, usd: 1.69 })]), /The run cost \$1\.69\.$/);
  assert.match(say([row({}), agent({ usd: 1.69 })]), /A run costs about \$1\.69\.$/);
});

test("the agent loses, and it says so", () => {
  const text = say([row({}), agent({ f1: 0.6, false_claims: 2.33 })]);
  assert.match(text, /It scores 0\.60 .* and loses to the profiler, .* which scores 0\.71\./);
  assert.match(text, / and made 2\.3 false claims per run, on average\./);
});

test("a tie is called a tie", () => {
  assert.match(say([row({}), agent({ f1: 0.7101 })]), /the same as the profiler/);
});

test("a single prompt that does better is not hidden", () => {
  const prompt = agent({ system: "single_shot", f1: 0.97 });
  assert.match(say([row({}), agent(), prompt]), /A single prompt with no tools \(Opus 5\.6\) does better, at 0\.97\./);
});

test("the variant without the verifier is never the headline", () => {
  const h = headline([row({}), agent(), agent({ system: "agent_unverified", f1: 1 })])!;
  assert.equal(h.star.system, "agent");
  assert.deepEqual(h.rows.map((r) => r.system), ["agent", "profiler"]);
});

test("prefers the merged database once the agent ran on it", () => {
  const merged = row({ dataset: "merged", f1: 0.4 });
  assert.equal(headline([row({}), agent(), merged])!.dataset, "heldout");
  assert.equal(headline([row({}), agent(), merged, agent({ dataset: "merged", f1: 0.8 })])!.dataset, "merged");
  // the first sentence on the page must not sound like two real companies
  assert.match(say([merged, agent({ dataset: "merged", f1: 0.8 })]), /^On a made-up database of two merged companies/);
});

test("version 2 gets no praise for the database it was improved on", () => {
  const merged = [row({ dataset: "merged", f1: 0.56 }), agent({ dataset: "merged", f1: 0.8 })];
  const trial = agent({ system: "agent_v2", dataset: "merged", f1: 0.99, runs: 1 });
  const h = headline([...merged, trial])!;
  assert.equal(h.star.system, "agent");
  assert.deepEqual(h.rows.map((r) => r.system), ["agent", "profiler"]);
  // not even when nothing else ran there
  assert.equal(headline([row({}), agent(), trial])!.dataset, "heldout");
});

test("fresh with both versions and other systems", () => {
  const on = (over: Partial<Summary>) => agent({ dataset: "fresh", model: "claude-sonnet-5-6", ...over });
  const rows = [row({ dataset: "fresh" }), on({ f1: 0.9 }), on({ system: "agent_v2", f1: 0.93 }), on({ system: "single_shot", f1: 0.8 })];
  assert.match(say(rows), /^On the back office of a made-up town, which no model has seen, version 2 of the agent running on Sonnet 5\.6 found 100%/);
  assert.deepEqual(headline(rows)!.rows.map((r) => r.system), ["agent_v2", "agent", "single_shot", "profiler"]);
  assert.match(say(rows.map((r) => (r.system === "agent" ? { ...r, f1: 0.95 } : r))), /seen, the agent running on Sonnet 5\.6 found/);
});

test("unknown databases and systems still read as a sentence", () => {
  const text = say([row({ dataset: "hr_dump", system: "new_thing" })]);
  assert.match(text, /The best system so far is new thing, .* On the hr_dump database, it found/);
});

test("never rounds up to perfect", () => {
  assert.match(say([row({}), agent({ relationship_recall: 0.997 })]), /found 99% of the links .* on average/);
  assert.match(say([row({}), agent({ f1: 0.997, f1_max: 0.997 })]), /scores 0\.99 out of 1 \(0\.90 to 0\.99/);
});

test("a share is called an average unless every run had all of it", () => {
  assert.match(say([row({}), agent({ issue_recall: 1 })]), /5\.6 found 100% .* 100% of the planted data problems, and made no/);
  assert.match(say([row({}), agent({ runs: 1 })]), /5\.6 found 100% .* 93% of the planted data problems, and made no/);
});

test("a very cheap run", () => {
  assert.match(say([row({}), agent({ usd: 0.0073 })]), /A run costs about \$0\.007\./);
});
