// The result in one or two sentences, built from summary.json. It has to read
// correctly whoever wins, so every comparison is worded from the numbers.

import { aboutDatabase, aboutSystem, inDevelopment, modelName, sortDatabases } from "./about.ts";
import { type Summary, label } from "./data.ts";
import { allRuns, count, dollars, f1, percent } from "./format.ts";

export interface Headline {
  dataset: string;
  /** The row the sentence is about, and the run the page opens with. */
  star: Summary;
  /** The scores worth drawing next to the sentence, best first. */
  rows: Summary[];
  sentences: string[];
}

const kind = (r: Summary) => aboutSystem(r.system, r.model !== null).kind;

const best = (rows: Summary[]): Summary | undefined =>
  [...rows].sort((a, b) => b.f1 - a.f1 || a.usd - b.usd)[0];

/** Two scores that print the same are called the same. */
function compare(a: number, b: number): "above" | "below" | "same" {
  if (f1(a) === f1(b)) return "same";
  return a > b ? "above" : "below";
}

/** "the profiler", or a system nobody has described yet under its own name. */
const inText = (r: Summary) => {
  const { title, inText } = aboutSystem(r.system, r.model !== null);
  if (inText) return inText;
  return title === r.system.replace(/_/g, " ") ? title : `the ${title[0].toLowerCase()}${title.slice(1)}`;
};

const agentName = (r: Summary) =>
  `${aboutSystem(r.system, true).inText ?? "the agent"} running on ${modelName(r.model!)}` +
  (r.system === "hybrid" ? " (starting from the profiler's findings)" : "");

/** One run is weak evidence, so the sentence says when there is only one. */
const spread = (r: Summary) => {
  if (r.runs === 1) return r.model ? " in its only run" : "";
  return f1(r.f1_min) === f1(r.f1_max) ? ` in ${allRuns(r.runs)}` : ` (${f1(r.f1_min)} to ${f1(r.f1_max)} over ${r.runs} runs)`;
};

/** The numbers of several runs are means. Only a share of 100% and a count of 0
 *  say the same about every run. */
function foundText(r: Summary): string {
  const found = `found ${percent(r.relationship_recall)} of the links between tables and ` +
    `${percent(r.issue_recall)} of the planted data problems`;
  const varies = r.runs > 1 && (r.relationship_recall < 1 || r.issue_recall < 1);
  if (r.false_claims === 0) return `${found}, ${varies ? "on average, " : ""}and made no false claims`;
  const number = count(r.false_claims);
  return `${found}, and made ${number} false ${number === "1" ? "claim" : "claims"}` +
    (r.runs > 1 ? " per run, on average" : "");
}

export function headline(all: Summary[]): Headline | null {
  // a system does well on the database it was improved on, which proves nothing
  const rows = all.filter((r) => !inDevelopment(r));
  const datasets = sortDatabases(rows.map((r) => r.dataset));
  if (datasets.length === 0) return null;

  // the hardest database the agent has been run on, or simply the hardest one
  const isAgent = (r: Summary) => kind(r) === "agent" && r.model !== null;
  const dataset = datasets.find((d) => rows.some((r) => r.dataset === d && isAgent(r))) ?? datasets[0];
  const mine = rows.filter((r) => r.dataset === dataset);
  const about = aboutDatabase(dataset);

  const agent = best(mine.filter(isAgent));
  const plain = best(mine.filter((r) => r.model === null));
  const oneCall = best(mine.filter((r) => kind(r) === "one call"));

  if (!agent) {
    const star = best(mine)!;
    const which = star.model
      ? `is ${inText(star)} on ${modelName(star.model)}`
      : `is ${inText(star)}, which uses no AI model`;
    const sentences = [
      `The agent has no scored run yet. The best system so far ${which}.`,
      `${about.on}, it ${foundText(star)}.`,
      `It scores ${f1(star.f1)} out of 1${spread(star)}.`,
    ];
    return { dataset, star, rows: ranked(mine, star), sentences };
  }

  const sentences = [`${about.on}, ${agentName(agent)} ${foundText(agent)}.`];
  const score = `It scores ${f1(agent.f1)} out of 1${spread(agent)}`;
  if (plain) {
    const other = `${inText(plain)}, the best method with no AI model`;
    const side = compare(agent.f1, plain.f1);
    sentences.push(
      side === "same" ? `${score}, the same as ${other}.`
        : side === "above" ? `${score}. ${cap(other)}, scores ${f1(plain.f1)}.`
        : `${score} and loses to ${other}, which scores ${f1(plain.f1)}.`,
    );
  } else {
    sentences.push(`${score}.`);
  }
  // if one prompt does as well as the whole agent, the reader should hear it here
  if (oneCall && compare(oneCall.f1, agent.f1) !== "below") {
    const side = compare(oneCall.f1, agent.f1);
    sentences.push(
      `A single prompt with no tools (${modelName(oneCall.model!)}) ` +
        (side === "same" ? "scores the same." : `does better, at ${f1(oneCall.f1)}.`),
    );
  }
  sentences.push(agent.runs === 1 ? `The run cost ${dollars(agent.usd)}.` : `A run costs about ${dollars(agent.usd)}.`);
  return { dataset, star: agent, rows: ranked(mine, agent), sentences };
}

const cap = (text: string) => text[0].toUpperCase() + text.slice(1);

/** The best row of each system, best score first. Shows the star's own row for its system.
 *  A variant that only measures a part of the agent isn't a competitor. The scoreboard has it. */
function ranked(rows: Summary[], star: Summary): Summary[] {
  const systems = [...new Set(rows.filter((r) => kind(r) !== "test" || r === star).map((r) => r.system))];
  return systems
    .map((s) => (s === star.system ? star : best(rows.filter((r) => r.system === s))!))
    .sort((a, b) => b.f1 - a.f1 || label(a).localeCompare(label(b)));
}
