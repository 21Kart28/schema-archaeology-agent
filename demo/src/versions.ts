// Version 1 of the agent against version 2, on the one database that was made to
// compare them. There were two tests, each with a plan written before its first
// run (docs/exam-plan.md). Each is shown with its own runs only, as planned, and
// the verdicts are the ones in that file.

import { sortRows, type Summary } from "./data.ts";

export const EXAM = "fresh";

interface Test { model: string; name: string; from: number; to: number; verdict: string }

const TESTS: Test[] = [
  {
    model: "claude-haiku-5-5", name: "first test", from: 1, to: 5,
    verdict: "F1 was the planned test: no measurable difference. The false claims were not part of it, so they got a test of their own.",
  },
  {
    model: "claude-haiku-5-5", name: "second test", from: 6, to: 15,
    verdict: "Ten new runs of each, to test the false claims alone. No measurable difference, in false claims or in F1. The gap from the first test didn't come back.",
  },
  {
    model: "claude-sonnet-5-6", name: "first test", from: 1, to: 3,
    verdict: "False claims were the planned test: none to begin with, so version 2 had nothing to improve.",
  },
];

/** One version's runs in one test. */
export interface Side { f1: number[]; falseClaims: number[] }
export interface Comparison { model: string; name: string; verdict: string; one: Side; two: Side }

function side(row: Summary | undefined, test: Test): Side {
  const mine = (row?.run_ids ?? []).flatMap((id, i) => (id >= test.from && id <= test.to ? [i] : []));
  return { f1: mine.map((i) => row!.f1_runs[i]), falseClaims: mine.map((i) => row!.false_runs[i]) };
}

/** The tests that have all their runs. */
export function comparisons(rows: Summary[]): Comparison[] {
  const mine = sortRows(rows.filter((r) => r.dataset === EXAM));
  return TESTS.flatMap((test) => {
    const [one, two] = ["agent", "agent_v2"].map((system) =>
      side(mine.find((r) => r.system === system && r.model === test.model), test));
    const planned = test.to - test.from + 1;
    if (one.f1.length < planned || two.f1.length < planned) return [];
    return [{ model: test.model, name: test.name, verdict: test.verdict, one, two }];
  });
}
