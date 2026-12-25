// Types for the files the Python side writes into results/, and the
// functions that fetch them. Nothing here is computed in the browser
// except how often each planted item was found across a system's runs.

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
  false_claims: number;
  rejected: number;
  steps: number;
  usd: number;
}

/** score.json: how one run did against the ground truth. */
export interface Score {
  f1: number;
  correct: number;
  false: number;
  missed: number;
  relationships: { found: string[]; missed: string[]; wrong: string[]; unsupported: string[] };
  issues: { found: string[]; missed: string[]; failed: string[]; unmatched: string[]; allowed: string[] };
}

/** report.json: what one run claimed. */
export interface Report {
  queries: { id: string; sql: string }[];
  relationships: { from: string; to: string; note?: string; stats?: { orphans: number } }[];
  issues: { table: string; kind?: string; description: string; evidence: string; rows?: number }[];
  rejected: { type: string; from?: string; to?: string; table?: string; description?: string; reason: string }[];
  summary: string | null;
  run?: { model: string; stopped: string; steps: number; usd: number; seconds: number };
}

export interface ToolCall {
  id: string;
  name: string;
  input: Record<string, unknown>;
}

/** One line of trace.jsonl. */
export type TraceEvent =
  | { type: "start"; model: string; task: string }
  | { type: "model"; step: number; text: string; calls: ToolCall[]; usd: number; seconds: number }
  | { type: "tool"; step: number; id: string; name: string; input: Record<string, unknown>; result: string; error: boolean }
  | { type: "end"; stopped: string; steps: number; usd: number };

/** One step of a run: what the model said and asked for, and what came back. */
export interface Step {
  step: number;
  text: string;
  usd: number;
  seconds: number;
  calls: { call: ToolCall; result: string; error: boolean }[];
}

export const label = (s: Summary) => (s.model ? `${s.system}@${s.model}` : s.system);

const folder = (s: Summary, run: number) => `results/${s.dataset}/${label(s)}/run${run}`;

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
}

export const loadSummary = () => getJson<Summary[]>("results/summary.json");
export const loadScore = (s: Summary, run: number) => getJson<Score>(`${folder(s, run)}/score.json`);
export const loadReport = (s: Summary, run: number) => getJson<Report>(`${folder(s, run)}/report.json`);

/** The steps of a run, or null for a system with no model (it has no trace). */
export async function loadSteps(s: Summary, run: number): Promise<Step[] | null> {
  if (!s.model) return null;
  const response = await fetch(`${folder(s, run)}/trace.jsonl`);
  if (!response.ok) return null;
  const events: TraceEvent[] = (await response.text())
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line));

  const steps: Step[] = [];
  for (const event of events) {
    if (event.type === "model") {
      steps.push({
        step: event.step,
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
    }
  }
  return steps;
}

/** For each planted item, the share of a system's runs that found it (0 to 1). */
export async function foundShare(s: Summary): Promise<{ items: string[]; share: Map<string, number>; kinds: Map<string, "relationship" | "issue"> }> {
  const scores = await Promise.all(
    Array.from({ length: s.runs }, (_, i) => loadScore(s, i + 1)),
  );
  const share = new Map<string, number>();
  const kinds = new Map<string, "relationship" | "issue">();
  const items: string[] = [];
  for (const score of scores) {
    for (const [kind, part] of [["relationship", score.relationships], ["issue", score.issues]] as const) {
      for (const name of [...part.found, ...part.missed]) {
        if (!kinds.has(name)) {
          kinds.set(name, kind);
          items.push(name);
        }
      }
      for (const name of part.found) share.set(name, (share.get(name) ?? 0) + 1 / scores.length);
    }
  }
  return { items, share, kinds };
}
