// Version 1 of the agent against version 2, on the one database that was made to
// compare them. No verdict in here. When a difference counts as real was written
// down before the first run, in docs/exam-plan.md.

import { sortRows, type Summary } from "./data.ts";

export const EXAM = "fresh";

/** Runs of each version that the plan asks for. Other models are not part of it. */
const PLANNED: Record<string, number> = { "claude-haiku-5-5": 5, "claude-sonnet-5-6": 3 };

export interface Comparison { model: string; one: Summary; two: Summary }

/** One entry per model that both versions ran on. Empty until there are results. */
export function comparisons(rows: Summary[]): Comparison[] {
  const mine = sortRows(rows.filter((r) => r.dataset === EXAM && r.model !== null));
  return mine.filter((r) => r.system === "agent").flatMap((one) => {
    const two = mine.find((r) => r.system === "agent_v2" && r.model === one.model);
    return two ? [{ model: one.model!, one, two }] : [];
  });
}

/** Whether every run of one version is on the same side of every run of the
 *  other. A tie between the nearest two is an overlap, as in the plan. */
export const overlap = (a: number[], b: number[]) =>
  Math.min(...a) <= Math.max(...b) && Math.min(...b) <= Math.max(...a);

const say = (a: number[], b: number[]) => (overlap(a, b) ? "the runs overlap" : "no overlap between the runs");

export function overlapText({ model, one, two }: Comparison): string {
  const fewest = Math.min(one.runs, two.runs);
  const both = `Verified F1: ${say(one.f1_runs, two.f1_runs)}. False claims: ${say(one.false_runs, two.false_runs)}.`;
  if (!PLANNED[model]) return `${both} This model is not part of the plan.`;
  if (fewest < PLANNED[model]) {
    return `The plan asks for ${PLANNED[model]} runs of each version, and one has ${fewest}. That is too few to compare them.`;
  }
  return both;
}
