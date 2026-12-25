import assert from "node:assert/strict";
import { test } from "node:test";
import { type Report, type Score, type Step, claimName, verdicts } from "./data.ts";
import { answer, claimsOf, momentsOf, opening, storedClaim } from "./moments.ts";

let n = 0;
const call = (name: string, input: Record<string, unknown>, result: string, error = false): Step["calls"][number] =>
  ({ call: { id: `c${n++}`, name, input }, result, error });
const step = (number: number, thinking: string, ...calls: Step["calls"]): Step =>
  ({ step: number, thinking, text: "", usd: 0, seconds: 1, calls });
const claim = (from: string, to: string, result: string, when?: string) =>
  call("record_relationship", { from_column: from, to_column: to, ...(when ? { when } : {}) }, result);

const REF = { from: "move.ref", to: "orders.id" };
const steps = [
  step(1, "", call("list_tables", {}, "[]")),
  step(2, "", claim("a.x", "b.id", "accepted as r1 (a.x -> b.id).")),
  step(3, "Two meanings.",
    claim(REF.from, REF.to, "accepted as r2 (move.ref -> orders.id when kind IN ('S')). But the same values also fit c.id.", "kind IN ('S')"),
    claim(REF.from, REF.to, "accepted as r3 (move.ref -> orders.id when kind = 'T'). 4 rows point at a missing parent.", "kind = 'T'"),
    claim(REF.from, REF.to, "already recorded as r3", "kind = 'T'"),
    call("record_issue", { table: "a", description: "bad", evidence_query: "SELECT 1" }, "accepted as i1, 17 rows.")),
  step(4, "", call("retract_claim", { id: "r1", reason: "names differ" }, "took back r1 (a.x -> b.id)."),
    call("retract_claim", { id: "r9", reason: "typo" }, "error: there is no claim r9", true)),
  step(5, "", claim("a.x", "b.id", "accepted as r4 (a.x -> b.id).")),
];
const report: Report = {
  queries: [], summary: null, rejected: [],
  relationships: [{ id: "r2", ...REF, when: "kind IN ('S')" }, { id: "r3", ...REF, when: "kind = 'T'" }, { id: "r4", from: "a.x", to: "b.id" }],
  issues: [{ id: "i1", table: "a", description: "bad", evidence: "q1" }],
  retracted: [{ type: "relationship", id: "r1", from: "a.x", to: "b.id", reason: "names differ" }],
};
const score = (relationships: Partial<Score["relationships"]>): Score => ({
  f1: 1, correct: 1, false: 0, missed: 0,
  relationships: { found: [], missed: [], wrong: [], unsupported: [], ...relationships },
  issues: { found: [], missed: [], failed: [], unmatched: [], allowed: [] },
});
const moments = momentsOf(steps);

test("a claim is named the way score.py names it", () => {
  assert.equal(claimName(report.relationships[1]), "move.ref -> orders.id when kind = 'T'");
  assert.equal(claimName(report.relationships[2]), "a.x -> b.id");
});

test("each condition has its own verdict", () => {
  const judge = verdicts(score({
    found: ["a.x -> b.id"], wrong: ["move.ref -> orders.id when kind = 'T'"], conditional: ["move.ref -> orders.id when kind IN ('S')"],
  }), report);
  assert.deepEqual(report.relationships.map(judge.relationship), ["conditional", "wrong", "right"]);
});

test("two true claims about one pair are one relationship found", () => {
  const judge = verdicts(score({ found: ["Move.ref -> orders.id"] }), report);
  assert.deepEqual(report.relationships.slice(0, 2).map(judge.relationship), ["right", "conditional"]);
});

test("says whether taking a claim back was right, when the key can tell", () => {
  const [gone] = report.retracted!;
  assert.equal(verdicts(score({ missed: ["A.x -> b.id"] }), report).retracted(gone), "right");
  assert.equal(verdicts(score({}), report).retracted(gone), "wrong");
  assert.equal(verdicts(score({}), report).retracted({ ...gone, when: "k = 1" } as typeof gone), null);
});

test("a claim disappears when it is taken back, and can come again", () => {
  const { relationships, problems } = claimsOf(moments);
  assert.deepEqual(relationships.map((c) => [c.id, c.when, c.made, c.undone]), [
    ["r1", undefined, 1, 6], ["r2", "kind IN ('S')", 2, Infinity], ["r3", "kind = 'T'", 3, Infinity], ["r4", undefined, 8, Infinity],
  ]);
  assert.deepEqual(problems.map((c) => c.id), ["i1"]);
});

test("the answer doesn't repeat the claim, also when the condition has brackets", () => {
  const say = (i: number) => answer(moments[i], storedClaim(moments[i], report));
  assert.equal(say(1), "");
  assert.equal(say(2), "But the same values also fit c.id.");
  assert.equal(say(3), "4 rows point at a missing parent.");
  assert.equal(say(5), "17 rows.");
  assert.equal(storedClaim(moments[6], report)!.id, "r1");
});

test("a trace of version 1 reads as before", () => {
  const old = momentsOf([step(1, "", claim("A.x", "B.id", "accepted. 21 rows point at a missing parent."),
    claim("a.x", "b.id", "already recorded"), call("record_issue", { table: "a", description: "bad" }, "accepted, 3 rows."))]);
  assert.equal(answer(old[0]), "21 rows point at a missing parent.");
  assert.equal(answer(old[2]), "3 rows.");
  assert.equal(storedClaim(old[0], report)!.id, "r4");
  assert.equal(claimsOf(old).relationships.length, 1);
});

test("opens at the first claim with reasoning, or the first one taken back", () => {
  assert.equal(opening(moments), 2);
  assert.equal(opening(momentsOf([steps[0], steps[1], steps[3]])), 2);
  assert.equal(opening(momentsOf([steps[0], steps[1]])), 1);
  assert.equal(opening(momentsOf([steps[0]])), 0);
});
