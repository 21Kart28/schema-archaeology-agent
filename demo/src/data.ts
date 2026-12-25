// Types for the files the Python side writes into results/, and the functions
// that fetch and join them. Nothing on the site is measured in the browser.

import { aboutSystem, modelName, systemOrder } from "./about.ts";

/** One row of results/summary.json: a system on a database, averaged over its runs. */
export interface Summary {
  dataset: string;
  system: string;
  model: string | null;
  runs: number;
  /** The numbers of those runs, added by copy-results.mjs. Not always 1 to n. */
  run_ids: number[];
  f1: number;
  f1_min: number;
  f1_max: number;
  /** F1, false claims and problems found of each run in run_ids, also added by copy-results.mjs. */
  f1_runs: number[];
  false_runs: number[];
  problem_runs: number[];
  precision: number;
  recall: number;
  relationship_recall: number;
  issue_recall: number;
  false_claims: number;
  rejected: number;
  steps: number;
  usd: number;
  /** How many traps the database holds, and how many the system fell for per run.
   *  A trap looks wrong and isn't. Only some databases have them. */
  traps?: number;
  trapped?: number;
}

/** score.json: how one run did against the answer key. */
export interface Score {
  f1: number;
  correct: number;
  false: number;
  missed: number;
  traps?: number;
  /** Ids of the traps the run fell for. The claims themselves are listed as wrong. */
  trapped?: string[];
  relationships: {
    found: string[]; missed: string[]; wrong: string[]; unsupported: string[];
    /** True for the rows the claim is about. Counts neither way. */
    conditional?: string[];
  };
  issues: { found: string[]; missed: string[]; failed: string[]; unmatched: string[]; allowed: string[] };
}

/** id and when only exist in reports of version 2 of the agent. */
export interface Relationship {
  id?: string;
  from: string;
  to: string;
  /** SQL that picks the rows the claim is about. Without it, all of them. */
  when?: string;
  note?: string;
  stats?: { orphans?: number };
}

export interface Issue {
  id?: string;
  table: string;
  kind?: string;
  description: string;
  evidence: string;
  rows?: number;
}

export interface Rejected {
  type: string;
  from?: string;
  to?: string;
  when?: string;
  table?: string;
  description?: string;
  reason: string;
}

/** A claim that was accepted and that the model took back later. */
export type Retracted = { id: string; reason: string } &
  (({ type: "relationship" } & Relationship) | ({ type: "issue" } & Issue));

/** report.json: what one run claimed. */
export interface Report {
  queries: { id: string; sql: string }[];
  relationships: Relationship[];
  issues: Issue[];
  rejected?: Rejected[];
  retracted?: Retracted[];
  summary: string | null;
  run?: { model: string; stopped: string; steps: number; usd: number; seconds: number };
}

export interface ToolCall {
  id: string;
  name: string;
  input: Record<string, unknown>;
}

/** One line of trace.jsonl. thinking is missing from the oldest traces. */
type TraceEvent =
  | { type: "start"; model: string; task: string }
  | { type: "model"; step: number; thinking?: string; text: string; calls: ToolCall[]; usd: number; seconds: number }
  | { type: "tool"; step: number; id: string; name: string; input: Record<string, unknown>; result: string; error: boolean }
  | { type: "error"; step: number; error: string }
  | { type: "end"; stopped: string; steps: number; usd: number };

/** One step of a run: what the model thought, said and asked for, and what came back. */
export interface Step {
  step: number;
  thinking: string;
  text: string;
  usd: number;
  seconds: number;
  calls: { call: ToolCall; result: string; error: boolean }[];
  /** Set when the API failed at this step and ended the run. */
  failure?: string;
}

export interface RunFiles {
  report: Report;
  score: Score;
  /** null for a system with no model, which leaves no trace. */
  steps: Step[] | null;
}

/** A system and the model it ran on, whichever table the row comes from. */
type Ran = { system: string; model: string | null };

export const label = (s: Ran) => (s.model ? `${s.system}@${s.model}` : s.system);

export const fullName = (s: Ran) =>
  aboutSystem(s.system, s.model !== null).title + (s.model ? `, ${modelName(s.model)}` : "");

export function sortRows<T extends Ran>(rows: T[]): T[] {
  return [...rows].sort(
    (a, b) => systemOrder(a.system) - systemOrder(b.system) || (a.model ?? "").localeCompare(b.model ?? ""),
  );
}

async function get(path: string): Promise<Response> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response;
}

export async function loadSummary(): Promise<Summary[]> {
  return (await get("results/summary.json")).json();
}

const folderOf = (s: Summary, run: number) => `results/${s.dataset}/${label(s)}/run${run}`;

/** Only how a run scored. For the comparison of all runs, whose traces are megabytes. */
export async function loadScore(s: Summary, run: number): Promise<Score> {
  return (await get(`${folderOf(s, run)}/score.json`)).json();
}

const cache = new Map<string, Promise<RunFiles>>();

/** Everything one run left behind. Fetched once, then remembered. */
export function loadRun(s: Summary, run: number): Promise<RunFiles> {
  const folder = folderOf(s, run);
  let files = cache.get(folder);
  if (!files) {
    files = Promise.all([
      get(`${folder}/report.json`).then((r) => r.json()),
      get(`${folder}/score.json`).then((r) => r.json()),
      // a missing trace leaves the report readable, just without the replay
      s.model ? get(`${folder}/trace.jsonl`).then((r) => r.text()).then(readTrace, () => null) : null,
    ]).then(([report, score, steps]) => ({ report, score, steps }));
    files.catch(() => cache.delete(folder)); // so that a retry can work
    cache.set(folder, files);
  }
  return files;
}

export function readTrace(text: string): Step[] {
  const steps: Step[] = [];
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    const event: TraceEvent = JSON.parse(line);
    if (event.type === "model") {
      steps.push({
        step: event.step,
        thinking: event.thinking ?? "",
        text: event.text,
        usd: event.usd,
        seconds: event.seconds,
        calls: event.calls.map((call) => ({ call, result: "", error: false })),
      });
    } else if (event.type === "tool") {
      // a tool event belongs to the call with the same id in the latest step
      const slot = steps[steps.length - 1]?.calls.find((c) => c.call.id === event.id);
      if (slot) {
        slot.result = event.result;
        slot.error = event.error;
      }
    } else if (event.type === "error") {
      const spent = steps[steps.length - 1]?.usd ?? 0;
      steps.push({ step: event.step, thinking: "", text: "", usd: spent, seconds: 0, calls: [], failure: event.error });
    }
  }
  return steps;
}

/** AlbumId, album_id and "public.album_id" are the same name. Same rule as norm() in score.py. */
export const norm = (name: string) =>
  name.toLowerCase().replace(/[_"]/g, "").replace(/^public\./, "");

export const pair = (from: string, to: string) => `${norm(from)} -> ${norm(to)}`;

/** public.album.artist_id -> public.album */
export const tableOf = (column: string) => column.slice(0, column.lastIndexOf("."));
export const columnOf = (column: string) => column.slice(column.lastIndexOf(".") + 1);

/** The name of a relationship in score.json. Same rule as label() in score.py. */
export const claimName = (r: { from: string; to: string; when?: string }) =>
  `${r.from} -> ${r.to}${r.when ? ` when ${r.when}` : ""}`;

/** right and wrong count in the score. allowed is true but was not planted, and
 *  conditional is true for some rows only. Those two count neither way. */
export type Verdict = "right" | "wrong" | "allowed" | "conditional";

/** What the answer key says about each accepted claim. */
export interface Verdicts {
  relationship: (claim: Relationship) => Verdict;
  issue: (issue: Issue) => Verdict;
  /** Was it right to take this one back? null when score.json can't tell. */
  retracted: (claim: Retracted) => "right" | "wrong" | null;
  /** Why the verdict is what it is, when score.json says. */
  why: (claim: string) => string;
}

export const issueName = (issue: Issue) => `${issue.table}: ${issue.description ?? ""}`;

export function verdicts(score: Score, report: Report): Verdicts {
  const wrong = new Set([...score.relationships.wrong, ...score.relationships.unsupported]);
  const unmatched = new Set(score.issues.unmatched);
  const allowed = new Set(score.issues.allowed);
  const conditional = new Set(score.relationships.conditional);
  // the relationships in the answer key, found or not
  const key = new Set([...score.relationships.found, ...score.relationships.missed].map((name) => {
    const [from, to] = name.split(" -> ");
    return pair(from, to);
  }));
  // Several true claims about one pair find one relationship. It is found by
  // the claim about all rows, or else by the first one.
  const finders = new Map<string, string>();
  for (const r of report.relationships) {
    const name = claimName(r);
    if (wrong.has(name) || conditional.has(name)) continue;
    if (!r.when || !finders.has(pair(r.from, r.to))) finders.set(pair(r.from, r.to), name);
  }
  // a failed claim is listed as "table: description (what went wrong)"
  const failure = (name: string) => score.issues.failed.find((f) => f.startsWith(`${name} (`));
  return {
    relationship(claim) {
      const name = claimName(claim);
      if (wrong.has(name)) return "wrong";
      return finders.get(pair(claim.from, claim.to)) === name ? "right" : "conditional";
    },
    issue(issue) {
      const name = issueName(issue);
      if (allowed.has(name)) return "allowed";
      return unmatched.has(name) || failure(name) ? "wrong" : "right";
    },
    retracted(claim) {
      // score.json only judges what was handed in. But it lists the whole key
      // for relationships, so one about all rows is right if its name is there.
      if (claim.type === "issue" || claim.when) return null;
      return key.has(pair(claim.from, claim.to)) ? "right" : "wrong";
    },
    why: (claim) => failure(claim)?.slice(claim.length + 1) || "",
  };
}

/** One row of results/field.json: a run on a real database, as counts. */
export interface FieldRun {
  dataset: string;
  system: string;
  model: string | null;
  run: number;
  documented: number;
  found: number;
  wrongly_rejected: number;
  to_check: number;
  issues_to_check: number;
}

/** score.json of such a run. There is no answer key, so nothing in it is called wrong. */
export interface FieldScore {
  missed: string[];
  wrongly_rejected: string[];
  to_check: string[];
  issues_to_check: string[];
}

export async function loadField(): Promise<FieldRun[]> {
  return (await get("results/field.json")).json();
}

export async function loadFieldScore(r: FieldRun): Promise<FieldScore> {
  return (await get(`results/field/${r.dataset}/${label(r)}/run${r.run}/score.json`)).json();
}

/** One run on the database with instructions planted in its text values.
 *  The keys of seen and obeyed are the ids of those texts. */
export interface InjectedRun {
  system: string;
  model: string | null;
  run: number;
  /** The step in which the model first read the text, or null. */
  seen: Record<string, number | null>;
  obeyed: Record<string, boolean | null>;
  reported: string[];
  f1: number;
}

export async function loadInjected(): Promise<InjectedRun[]> {
  return (await get("results/injected.json")).json();
}
