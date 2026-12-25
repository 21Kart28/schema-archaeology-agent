// What happens at each tool call of a run, and what the run has found by then.
// No drawing in here, so that npm test can check it.

import { type Report, type Retracted, type Step, claimName, norm, pair } from "./data.ts";

/** One tool call of a step. A step without calls is a moment too. */
export interface Moment { step: Step; call: Step["calls"][number] | null; n: number }

export const momentsOf = (steps: Step[]): Moment[] =>
  steps.flatMap((step): Moment[] =>
    step.calls.length ? step.calls.map((call, i) => ({ step, call, n: i + 1 })) : [{ step, call: null, n: 1 }]);

export const isClaim = (name: string) => name.startsWith("record_");

export const accepted = (m: Moment) => m.call !== null && isClaim(m.call.call.name) && !m.call.error;
export const rejected = (m: Moment) => m.call !== null && isClaim(m.call.call.name) && m.call.error;
/** The model takes back a claim it made earlier. Only version 2 of the agent can. */
export const takenBack = (m: Moment) => m.call !== null && m.call.call.name === "retract_claim" && !m.call.error;
/** The same claim a second time. It is accepted, and nothing new. */
const again = (m: Moment) => m.call!.result.startsWith("already");

export function outcome(m: Moment): string {
  if (m.step.failure) return "API error";
  if (!m.call) return "no tool call";
  if (rejected(m)) return "rejected";
  if (accepted(m)) return "accepted";
  if (takenBack(m)) return "taken back";
  return m.call.error ? "error" : "read";
}

/** r3, for a claim that was "accepted as r3 (...)". Version 1 gives no ids. */
export const idOf = (m: Moment) => m.call?.result.match(/^accepted as (\w+)/)?.[1];

type Stored = Report["relationships"][number] | Report["issues"][number] | Retracted;

/** The claim as the report has it, because the model may have spelled it differently. */
export function storedClaim(m: Moment, report: Report): Stored | undefined {
  if (!m.call) return undefined;
  const { call, error } = m.call;
  const id = takenBack(m) ? call.input.id : idOf(m);
  if (id) return [...report.relationships, ...report.issues, ...(report.retracted ?? [])].find((c) => c.id === id);
  if (error || !isClaim(call.name)) return undefined;
  const text = (key: string) => String(call.input[key] ?? "");
  return call.name === "record_relationship"
    ? report.relationships.find((r) => pair(r.from, r.to) === pair(text("from_column"), text("to_column")) && (r.when ?? "") === text("when").trim())
    : report.issues.find((i) => i.description === text("description") && norm(i.table) === norm(text("table")));
}

/** A relationship the run claims, with the moments at which it appears and disappears. */
export interface Claimed { id: string; from: string; to: string; when?: string; made: number; undone: number }

/** Every relationship and data problem that was accepted, in order. */
export function claimsOf(moments: Moment[]): { relationships: Claimed[]; problems: Omit<Claimed, "from" | "to">[] } {
  const undone = new Map<string, number>();
  moments.forEach((m, i) => { if (takenBack(m)) undone.set(String(m.call!.call.input.id), i); });
  const relationships: Claimed[] = [], problems: Omit<Claimed, "from" | "to">[] = [];
  const seen = new Set<string>();
  moments.forEach((m, made) => {
    if (!accepted(m) || again(m)) return;
    const { name, input } = m.call!.call;
    const id = idOf(m) ?? "";
    const when = String(input.when ?? "").trim() || undefined;
    if (name === "record_issue") problems.push({ id, made, undone: undone.get(id) ?? Infinity });
    if (name !== "record_relationship") return;
    const from = String(input.from_column), to = String(input.to_column);
    const key = id || `${norm(from)} ${norm(to)}`; // the oldest traces don't say "already"
    if (seen.has(key) || !from.includes(".") || !to.includes(".")) return;
    seen.add(key);
    relationships.push({ id, from, to, when, made, undone: undone.get(id) ?? Infinity });
  });
  return { relationships, problems };
}

/** Where a replay opens: the first claim that was accepted with its reasoning
 *  next to it, or the first one that was taken back. The list of tables that
 *  every run starts with says nothing about it. */
export function opening(moments: Moment[]): number {
  const worth = moments.findIndex((m) => (accepted(m) && m.step.thinking !== "") || takenBack(m));
  return Math.max(0, worth >= 0 ? worth : moments.findIndex(accepted));
}

/** What the verifier answered, without the part that only repeats the claim. */
export function answer(m: Moment, stored?: Stored): string {
  const { result } = m.call!;
  const id = idOf(m);
  let text = result.replace(/^(rejected: |accepted[.,] ?)/, "");
  if (id) {
    text = result.slice(`accepted as ${id}`.length);
    // "accepted as r3 (a.b -> c.d when x = 1). But ..." A condition can have brackets in it
    const name = stored && "from" in stored ? ` (${claimName(stored)})` : "";
    if (name && text.startsWith(name)) text = text.slice(name.length);
    text = text.replace(/^[.,] ?/, "");
  }
  return text && text[0].toUpperCase() + text.slice(1);
}
