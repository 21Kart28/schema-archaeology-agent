import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Input, Result, sayCall } from "./Call.tsx";
import { type Report, type Retracted, type Step, type Verdicts, norm, tableOf } from "./data.ts";
import { dollars, plural, seconds } from "./format.ts";
import {
  type Moment, accepted, answer, claimsOf, isClaim, momentsOf, opening, outcome, rejected, storedClaim, takenBack,
} from "./moments.ts";
import TableMap, { type Line } from "./TableMap.tsx";

// A run, one tool call at a time: what the model was thinking, what it asked
// for, what came back, and the map as it stood at that moment.

const SPEEDS = [1, 2, 4];

export default function Replay(props: {
  steps: Step[];
  report: Report;
  verdicts: Verdicts;
  /** Whether this system's claims go through the verifier. */
  checked: boolean;
  start: [number, number] | null;
  onMove: (at: [number, number]) => void;
}) {
  const { steps, report, verdicts, onMove } = props;
  const moments = useMemo(() => momentsOf(steps), [steps]);
  const [index, setIndex] = useState(() => {
    if (!props.start) return opening(moments);
    const [step, call] = props.start;
    const exact = moments.findIndex((m) => m.step.step === step && m.n === call);
    return Math.max(0, exact >= 0 ? exact : moments.findIndex((m) => m.step.step === step));
  });
  // where the replay opened by itself, until the reader moves
  const [opened, setOpened] = useState(!props.start && index > 0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [copied, setCopied] = useState(false);
  const section = useRef<HTMLDivElement>(null);
  const now = moments[index];
  const last = moments.length - 1;

  const go = useCallback((to: number) => {
    const next = Math.max(0, Math.min(last, to));
    setIndex(next);
    setOpened(false);
    setCopied(false);
    onMove([moments[next].step.step, moments[next].n]);
  }, [last, moments, onMove]);

  const byHand = (to: number) => { setPlaying(false); go(to); };

  useEffect(() => {
    if (!playing) return;
    if (index === last) { setPlaying(false); return; }
    // leave time to read the reasoning when a new step starts
    const words = now.n === 1 ? Math.min(now.step.thinking.length * 12, 6000) : 0;
    const timer = setTimeout(() => go(index + 1), (1300 + words) / speed);
    return () => clearTimeout(timer);
  }, [playing, index, speed, now, last, go]);

  const stepStart = (from: number, way: 1 | -1) => {
    if (way > 0) {
      const next = moments.findIndex((m, i) => i > from && m.step !== moments[from].step);
      return next < 0 ? last : next;
    }
    const first = moments.findIndex((m) => m.step === moments[from].step);
    return from > first ? first : moments.findIndex((m) => m.step === moments[Math.max(0, first - 1)].step);
  };

  const togglePlay = () => {
    if (!playing && index === last) go(0);
    setPlaying(!playing);
  };

  // Keys work when the focus is in the replay, or nowhere while it's on screen.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      const box = section.current!.getBoundingClientRect();
      const visible = box.top < innerHeight * 0.7 && box.bottom > innerHeight * 0.3;
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      if (target === document.body ? !visible : !section.current!.contains(target)) return;
      if (target.closest("select, input, .scroll")) return; // they use these keys themselves
      if (event.key === " " && !target.closest("button, a, summary, [role=button]")) togglePlay();
      else if (event.key === "ArrowRight") byHand(event.shiftKey ? stepStart(index, 1) : index + 1);
      else if (event.key === "ArrowLeft") byHand(event.shiftKey ? stepStart(index, -1) : index - 1);
      else return;
      event.preventDefault();
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });

  const firstClaim = moments.findIndex((m) => accepted(m) || rejected(m));
  const rejections = moments.flatMap((m, i) => (rejected(m) ? [i] : []));
  const retractions = moments.flatMap((m, i) => (takenBack(m) ? [i] : []));
  const nextOf = (places: number[]) => places.find((i) => i > index) ?? places[0];

  // Every relationship the run will claim has its place on the map from the
  // start, so nothing moves while playing. Lines appear as they are claimed. One
  // that is taken back is marked at that moment and gone after it.
  const claims = useMemo(() => claimsOf(moments), [moments]);
  const standing = (c: { made: number; undone: number }) => c.made <= index && index < c.undone;
  const lines = useMemo(() => {
    const shown = claims.relationships.map((c): Line => ({
      id: c.id, from: c.from, to: c.to, when: c.when,
      state: c.undone === index ? "retracted" : "accepted",
      hidden: index < c.made || index > c.undone,
      fresh: index === c.made || index === c.undone,
    }));
    const { from_column, to_column, when } = moments[index].call?.call.input ?? {};
    const from = String(from_column), to = String(to_column);
    if (rejected(moments[index]) && from.includes(".") && to.includes(".")) {
      shown.push({ from, to, when: when ? String(when) : undefined, state: "rejected", fresh: true });
    }
    return shown;
  }, [claims, moments, index]);
  const links = claims.relationships.filter(standing).length;
  const problems = claims.problems.filter(standing).length;
  const all = [...claims.relationships, ...claims.problems];
  const past = (places: number[]) => places.filter((i) => i <= index).length;
  // boxes for tables that only turn up in rejected claims or in problems
  const extra = useMemo(() => {
    const known = new Set(report.relationships.flatMap((r) => [norm(tableOf(r.from)), norm(tableOf(r.to))]));
    return [...new Set(report.issues.map((i) => i.table))].filter((t) => !known.has(norm(t)));
  }, [report]);

  const copyLink = async () => {
    onMove([now.step.step, now.n]);
    try {
      await navigator.clipboard.writeText(location.href);
      setCopied(true);
    } catch { /* no clipboard here. The address bar has the link too. */ }
  };

  const where = `Step ${now.step.step} of ${steps.length}` + (now.step.calls.length > 1 ? `, call ${now.n} of ${now.step.calls.length}` : "");
  const stored = storedClaim(now, report);
  const what = takenBack(now) && stored
    ? `Takes back ${"from" in stored ? `that ${stored.from} refers to ${stored.to}${stored.when ? ` when ${stored.when}` : ""}` : `the problem in ${stored.table}`}`
    : now.call ? sayCall(now.call.call) : now.step.failure ? "The API failed" : "Says something and calls nothing";

  return (
    <div className="replay" ref={section} tabIndex={-1}>
      <div className="controls">
        <div className="transport">
          <button onClick={() => byHand(index - 1)} disabled={index === 0} aria-label="Previous call"><Icon d="M15 5 L7 12 L15 19 z" /></button>
          <button className="play" onClick={togglePlay}>
            <Icon d={playing ? "M7 5 h4 v14 h-4 z M13 5 h4 v14 h-4 z" : "M7 4 L20 12 L7 20 z"} />{playing ? "Pause" : "Play"}
          </button>
          <button onClick={() => byHand(index + 1)} disabled={index === last} aria-label="Next call"><Icon d="M9 5 L17 12 L9 19 z" /></button>
          <label className="speed"><span className="sr">Speed</span>
            <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
              {SPEEDS.map((s) => <option key={s} value={s}>{s}x</option>)}
            </select>
          </label>
        </div>
        <div className="jumps">
          <button onClick={() => byHand(0)} disabled={index === 0}>Start</button>
          <button onClick={() => byHand(firstClaim)} disabled={firstClaim < 0}>First claim</button>
          {retractions.length > 0 && <button onClick={() => byHand(nextOf(retractions))}>Taken back ({retractions.length})</button>}
          <button onClick={() => byHand(nextOf(rejections))} disabled={!rejections.length}>
            {rejections.length ? `Rejected claims (${rejections.length})` : "No rejected claims"}
          </button>
          <button onClick={copyLink}>{copied ? "Link copied" : "Copy link to this moment"}</button>
        </div>
      </div>

      <div className="track">
        <div className={moments.length > 60 ? "cells dense" : "cells"} aria-hidden="true">
          {moments.map((m, i) => (
            <i key={i} className={`${outcome(m).replace(" ", "-")} ${m.n === 1 ? "first" : ""} ${i === index ? "on" : ""} ${i > index ? "ahead" : ""}`} />
          ))}
        </div>
        <input type="range" min={0} max={last} value={index} aria-label="Position in the run"
               aria-valuetext={`${where}. ${what}. ${outcome(now)}`} onChange={(e) => byHand(Number(e.target.value))} />
      </div>
      <p className="track-key">
        <span><i className="read" />reads the data</span>
        <span><i className="accepted" />claim accepted</span>
        <span><i className="rejected" />claim rejected</span>
        {retractions.length > 0 && <span><i className="taken-back" />claim taken back</span>}
        <span className="keys">Keys: left and right for a call, with shift for a step, space to play</span>
      </p>

      {opened && (
        <p className="opened">
          This is {takenBack(now) ? "the first claim it took back" : "the first claim it recorded"},{" "}
          {plural(index, "tool call")} into the run.{" "}
          <button className="link" onClick={() => byHand(0)}>Go to the beginning</button>
        </p>
      )}

      <div className="stage">
        <div className="moment">
          <p className="where">
            <strong>{where}</strong>
            <span>{now.step.seconds > 0 && `The model took ${seconds(now.step.seconds)}. `}{dollars(now.step.usd)} spent by now.</span>
          </p>
          {/* cut at a claim, so that the claim and the verdict are in sight too */}
          <Reasoning key={now.step.step} step={now.step} open={now.n === 1 && !(accepted(now) || rejected(now) || takenBack(now))} />
          {now.step.text && <div className="said"><h3>What it says</h3><p>{now.step.text}</p></div>}
          {now.step.failure && (
            <div className="verdict wrong"><strong>The API failed and the run ended here.</strong> {now.step.failure}</div>
          )}
          {now.call && (
            <article className="call">
              <h3>{what} <code>{now.call.call.name}</code></h3>
              <Input call={now.call.call} />
              {takenBack(now) && stored && "reason" in stored
                ? <TakenBack claim={stored} verdicts={verdicts} made={all.find((c) => c.undone === index)?.made} go={byHand} />
                : isClaim(now.call.call.name)
                ? <ClaimResult moment={now} stored={stored} verdicts={verdicts} checked={props.checked}
                               undone={all.find((c) => c.made === index && c.undone < Infinity)?.undone} go={byHand} />
                : <div className={now.call.error ? "came-back failed" : "came-back"}>
                    <h4>{now.call.error ? "What came back: an error" : "What came back"}</h4>
                    {/* a new key folds a long table up again for the next call */}
                    <Result key={index} text={now.call.result} />
                  </div>}
            </article>
          )}
        </div>
        <div className="sofar">
          <h3>Found so far</h3>
          <p>
            {plural(links, "relationship")}, {plural(problems, "data problem")}, {past(rejections)} rejected
            {retractions.length > 0 && `, ${past(retractions)} taken back`}
          </p>
          {lines.length + extra.length > 0 && <TableMap lines={lines} extra={extra} title="Relationships accepted so far" />}
        </div>
      </div>
    </div>
  );
}

const Icon = ({ d }: { d: string }) => <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path d={d} fill="currentColor" /></svg>;

/** Summaries of the reasoning come with **headings** in Markdown. */
function Reasoning({ step, open }: { step: Step; open: boolean }) {
  // a single prompt thinks for pages, which would push its claims off a phone's screen
  const [all, setAll] = useState(open && step.thinking.length < 1200);
  if (!step.thinking) {
    return step.failure || step.text ? null : <p className="quiet small">No reasoning was recorded for this step.</p>;
  }
  const long = step.thinking.length > 420;
  return (
    <div className="thinking">
      <h3>What it is thinking <span className="quiet small">(the API's summary)</span></h3>
      <p className={long && !all ? "cut" : ""}>
        {step.thinking.trim().replace(/\*\*\n+/g, "**\n").split(/\*\*(.+?)\*\*/).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))}
      </p>
      {long && <button className="link" onClick={() => setAll(!all)}>{all ? "Show less" : "Show all of it"}</button>}
    </div>
  );
}

const KEY = {
  right: "It is right.",
  wrong: "It is wrong, so it counts as a false claim.",
  allowed: "It is true but was not planted, so it doesn't count either way.",
  conditional: "It is true for the rows it is about. A claim like that counts neither way.",
};

/** The verifier's answer to a claim, and what the answer key said afterwards. */
function ClaimResult(props: {
  moment: Moment;
  stored: ReturnType<typeof storedClaim>;
  verdicts: Verdicts;
  checked: boolean;
  /** The moment at which the model takes it back, if it does. */
  undone: number | undefined;
  go: (to: number) => void;
}) {
  const { moment, stored, verdicts, checked, undone } = props;
  const { result, error } = moment.call!;
  const text = answer(moment, stored);
  const key = !stored || "reason" in stored ? null
    : "from" in stored ? verdicts.relationship(stored) : verdicts.issue(stored);
  const again = result.startsWith("already");
  const outcome = again ? "Already recorded." : !checked ? "Recorded without a check."
    : error ? "The verifier rejected it." : "The verifier accepted it.";
  return (
    <div className={error ? "verdict wrong" : "verdict right"}>
      <p><strong>{outcome}</strong> {!again && text}</p>
      {error && <p>The reason goes back to the model, which can fix the claim or drop it.</p>}
      {undone !== undefined && (
        <p>The model takes this claim back later. <button className="link" onClick={() => props.go(undone)}>Go there</button></p>
      )}
      {key && <p className="key-says">The answer key, which the model never sees: {KEY[key]}</p>}
    </div>
  );
}

/** A claim the model undoes, and whether that was a good idea. */
function TakenBack(props: { claim: Retracted; verdicts: Verdicts; made: number | undefined; go: (to: number) => void }) {
  const { claim, verdicts, made } = props;
  const key = verdicts.retracted(claim);
  return (
    <div className="verdict undone">
      <p>
        <strong>The claim is gone from the report.</strong> The verifier had accepted it, because it fits the data.
        {made !== undefined && <> <button className="link" onClick={() => props.go(made)}>Go to where it was made</button></>}
      </p>
      {key && (
        <p className="key-says">
          The answer key, which the model never sees: {key === "wrong"
            ? "The claim was wrong, so taking it back was right."
            : "The claim was right, so taking it back was a mistake."}
        </p>
      )}
    </div>
  );
}
