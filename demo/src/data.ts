// Types for the files the Python side writes into results/, and the functions
// that fetch and join them. Nothing on the site is measured in the browser.

import { aboutSystem, modelName, systemOrder } from "./about.ts";

/** One row of results/summary.json: a system on a database, averaged over its runs. */
export interface Summary {
  dataset: string;
  system: string;
  model: string | null;
  runs: number;
  f1: number;
  f1_min: number;
  f1_max: number;
  precision: number;
  recall: number;
  relationship_recall: number;
  issue_recall: number;
  false_claims: number;
  rejected: number;
  steps: number;
  usd: number;
}

/** score.json: how one run did against the answer key. */
export interface Score {
  f1: number;
  correct: number;
  false: number;
  missed: number;
  relationships: { found: string[]; missed: string[]; wrong: string[]; unsupported: string[] };
  issues: { found: string[]; missed: string[]; failed: string[]; unmatched: string[]; allowed: string[] };
}

export interface Relationship {
  from: string;
  to: string;
  note?: string;
  stats?: { orphans?: number };
}

export interface Issue {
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
  table?: string;
  description?: string;
  reason: string;
}

/** report.json: what one run claimed. */
export interface Report {
  queries: { id: string; sql: string }[];
  relationships: Relationship[];
  issues: Issue[];
  rejected?: Rejected[];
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

export const label = (s: Summary) => (s.model ? `${s.system}@${s.model}` : s.system);

export const fullName = (s: Summary) =>
  aboutSystem(s.system, s.model !== null).title + (s.model ? `, ${modelName(s.model)}` : "");

export function sortRows(rows: Summary[]): Summary[] {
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

const cache = new Map<string, Promise<RunFiles>>();

/** Everything one run left behind. Fetched once, then remembered. */
export function loadRun(s: Summary, run: number): Promise<RunFiles> {
  const folder = `results/${s.dataset}/${label(s)}/run${run}`;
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

/** right and wrong count in the score. allowed is true but was not planted, so it doesn't.
 *  trap is a false alarm the database was built to cause: it looks wrong and isn't. */
export type Verdict = "right" | "wrong" | "trap" | "allowed";

/** What the answer key says about each accepted claim. */
export interface Verdicts {
  relationship: (from: string, to: string) => Verdict;
  issue: (issue: Issue) => Verdict;
  /** Why the verdict is what it is, when score.json says. */
  why: (claim: string) => string;
}

export const issueName = (issue: Issue) => `${issue.table}: ${issue.description ?? ""}`;

export function verdicts(score: Score): Verdicts {
  const wrong = new Set([...score.relationships.wrong, ...score.relationships.unsupported]);
  const unmatched = new Set(score.issues.unmatched);
  const allowed = new Set([...score.issues.allowed, ...allowedRelationships(score)]);
  const traps = trapped(score);
  const trap = (name: string) => traps.get(name) ?? [...traps.keys()].find((t) => t.startsWith(`${name} (`))?.slice(name.length + 1);
  // a failed claim is listed as "table: description (what went wrong)"
  const failure = (name: string) => score.issues.failed.find((f) => f.startsWith(`${name} (`));
  return {
    relationship(from, to) {
      const name = `${from} -> ${to}`;
      if (allowed.has(name)) return "allowed";
      if (trap(name) !== undefined) return "trap";
      return wrong.has(name) ? "wrong" : "right";
    },
    issue(issue) {
      const name = issueName(issue);
      if (allowed.has(name)) return "allowed";
      if (trap(name) !== undefined) return "trap";
      return unmatched.has(name) || failure(name) ? "wrong" : "right";
    },
    why: (claim) => trap(claim) || failure(claim)?.slice(claim.length + 1) || "",
  };
}

const allowedRelationships = (score: Score) =>
  (score.relationships as { allowed?: string[] }).allowed ?? [];

/** Claims that fell into a planted trap, with the reason if there is one.
 *  Older score files have no such list, so every shape is optional here. */
export function trapped(score: Score): Map<string, string> {
  type Entry = string | { claim?: string; label?: string; why?: string; reason?: string };
  const places = [score, score.relationships, score.issues] as { trapped?: Entry[] }[];
  const found = new Map<string, string>();
  for (const entry of places.flatMap((place) => (Array.isArray(place.trapped) ? place.trapped : []))) {
    if (typeof entry === "string") found.set(entry, "");
    else if (entry.claim ?? entry.label) found.set((entry.claim ?? entry.label)!, entry.why ?? entry.reason ?? "");
  }
  return found;
}
