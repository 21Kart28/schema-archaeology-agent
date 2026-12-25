// The agent against two changed copies of itself, on the one database that was
// made to compare them. There were three tests, each with a plan written before
// its first run (docs/exam-plan.md). Each is shown with its own runs only, as
// planned, and the verdicts are the ones in that file.

import type { Summary } from "./data.ts";

export const EXAM = "fresh";

/** The runs that belong to a test: the numbers of the first and the last. */
type Runs = [number, number];
interface Test {
  model: string;
  name: string;
  against: "agent_v2" | "agent_notes";
  /** Runs of the plain agent, then of the changed one. */
  runs: [Runs, Runs];
  verdict: string;
}

const HAIKU = "claude-haiku-5-5";
const SONNET = "claude-sonnet-5-6";

const TESTS: Test[] = [
  {
    model: HAIKU, name: "first test", against: "agent_v2", runs: [[1, 5], [1, 5]],
    verdict: "F1 was the planned test: no measurable difference. The false claims were not part of it, so they got a test of their own.",
  },
  {
    model: HAIKU, name: "second test", against: "agent_v2", runs: [[6, 15], [6, 15]],
    verdict: "Ten new runs of each, to test the false claims. No measurable difference, in false claims or in F1. The gap from the first test didn't come back.",
  },
  {
    model: SONNET, name: "first test", against: "agent_v2", runs: [[1, 3], [1, 3]],
    verdict: "False claims were the planned test: none to begin with, so version 2 had nothing to improve.",
  },
  {
    model: HAIKU, name: "third test", against: "agent_notes", runs: [[16, 25], [1, 10]],
    verdict: "Problems found and F1 were the planned tests, and both differences are real. A run costs $0.047 instead of $0.025.",
  },
];

/** One system's runs in one test. */
export interface Side { f1: number[]; falseClaims: number[]; problems: number[] }
export interface Comparison { model: string; name: string; against: string; verdict: string; one: Side; two: Side }

function side(row: Summary | undefined, [from, to]: Runs): Side | null {
  const mine = (row?.run_ids ?? []).flatMap((id, i) => (id >= from && id <= to ? [i] : []));
  if (!row || mine.length < to - from + 1) return null;
  const pick = (values: number[]) => mine.map((i) => values[i]);
  return { f1: pick(row.f1_runs), falseClaims: pick(row.false_runs), problems: pick(row.problem_runs) };
}

/** The tests that have all their runs. */
export function comparisons(rows: Summary[]): Comparison[] {
  return TESTS.flatMap(({ model, name, against, runs, verdict }) => {
    const find = (system: string) =>
      rows.find((r) => r.dataset === EXAM && r.system === system && r.model === model);
    const one = side(find("agent"), runs[0]);
    const two = side(find(against), runs[1]);
    return one && two ? [{ model, name, against, verdict, one, two }] : [];
  });
}
