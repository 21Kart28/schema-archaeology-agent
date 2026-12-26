"""Why did a run miss what it missed? Sorts every miss and false claim by cause.

    python -m schema_archaeology.misses        # writes results/MISSES.md

A score says how much an LLM system missed. This says why, by rule, from the
files each run left behind. No model and no person judges anything here. The
databases have to be running, because the scorer's own code is used to see
which rows a claim was about.

Every missed item gets one cause, the first in MISSED that applies, and every
false claim the first in FALSE. The page opens with a few conclusions. Those are
counted from the same rows as the tables, so they can't get out of date.
"""

import json
import re
from collections import Counter, defaultdict

from .db import SQLiteDB, connect
from .evaluate import DATASETS, LLM, RESULTS, nice
from .fieldtest import FIELD
from .report import cell, flat
from .score import (MIN_OVERLAP, all_rows, expected_rows, label, load_truth, norm, overlap,
                    score)
from .verify import key

MISSED = {
    "took it back": "it was claimed, rightly, and the claim was taken back (only agent_v2 can)",
    "turned down": "it was claimed and the verifier said no",
    "wrong rows": "it was claimed, but less than half of the rows agree",
    "wrong parent": "the column was recorded as pointing somewhere else",
    "never looked": "no query or sample touched its table",
    "ran out": "the run hit a limit",
    "table read, not reported": "the run read the table and left this out of its report",
}
FALSE = {
    "trap": "it looks wrong and the database says why it isn't",
    "doesn't hold": "the verifier's check fails (only without the verifier)",
    "coincidence": "the values fit, but the column belongs to another key",
    "not in the answer key": "it holds, but nobody planted or allowed it",
}
VERDICTS = {
    "right": "the claim isn't in the answer key, or its condition can't be used",
    "wrong": "it is in the answer key",
    "empty column": "the referring column is null in every row, so the data can't say either way",
    "can't tell": "it's about a field database, and its owners' documentation doesn't settle it",
}
# The systems that explore. agent_unverified is the same agent, told that nobody checks
# its claims. hybrid is handed the profiler's list, so what it finds it didn't always
# find by itself.
EXPLORE = {"agent": ("agent", "agent_unverified"), "hybrid": ("hybrid",),
           "agent_v2": ("agent_v2",), "agent_notes": ("agent_notes",)}
# A claim can be turned down because its query ran into the 5 second limit. Judged under
# the same limit, the answer would depend on how fast the computer is.
PATIENCE = 60  # seconds
LIMITS = ("steps", "tokens", "seconds", "usd", "max_tokens")


def settle(truth, db):
    """Put the bad rows' keys into the answer key, so its queries run only once."""
    engine = "sqlite" if isinstance(db, SQLiteDB) else "postgres"
    for kind in ("issues", "allowed", "traps"):
        for item in truth.setdefault(kind, []):
            if "query" in item and item.get("only_in", "postgres") == engine:
                item["keys"] = list(expected_rows(db, item))
    return truth


def read_claims(events, report):
    """Every claim in a trace, with its line in the file. refused is the reason the
    verifier gave, or would have given to a system that runs without it."""
    unchecked = {claim_id(c): c["would_reject"] for c in report["relationships"] + report["issues"]
                 if "would_reject" in c}
    claims = []
    for line, e in enumerate(events, 1):
        # a call with bad arguments fails with "error:" and claims nothing
        if (e["type"] == "tool" and e["name"].startswith("record_")
                and not e["result"].startswith("error:")):
            c = dict(e["input"], line=line, step=e["step"])
            if "from_column" in c:
                c.update({"from": c["from_column"], "to": c["to_column"]})
            c["refused"] = (e["result"].removeprefix("rejected: ") if e["error"]
                            else unchecked.get(claim_id(c)))
            # agent_v2 is told an id for each claim, and can take it back by that id
            id_ = re.match(r"(?:accepted|already recorded) as (\w+)", e["result"])
            c["id"] = id_ and id_[1]
            claims.append(c)
        if e["type"] == "tool" and e["name"] == "retract_claim" and not e["error"]:
            for c in claims:
                if c["id"] == e["input"]["id"]:
                    c["taken_back"] = e["input"]["reason"]
    return claims


def claim_id(claim):
    if "from" in claim:
        return norm(claim["from"]), norm(claim["to"])
    return norm(claim["table"]), claim["description"]


def alone(claim, truth, db):
    """What the scorer says about one claim if it's the only one."""
    kind = "relationships" if "from" in claim else "issues"
    sql = claim.get("evidence_query") or f"{claim['from']} {claim['to']}"
    report = {"queries": [{"id": "q", "sql": sql}], "relationships": [], "issues": []}
    report[kind] = [dict(claim, evidence=["q"] if kind == "relationships" else "q")]
    return score(report, truth, db)


def last_look(events, system, table):
    """The last place in the trace where a query or a sample touched the table."""
    if system == "single_shot":
        return {"step": 1, "line": 1}  # the prompt has rows of every table in it
    for line, e in reversed(list(enumerate(events, 1))):
        seen = {"run_select": "query", "sample_rows": "table"}.get(e.get("name"))
        if seen and re.search(rf"\b{re.escape(table)}\b", str(e["input"].get(seen)), re.I):
            return {"step": e["step"], "line": line}
    return None


def taken_back(item, claims, truth, db):
    """The claim that found this item and was then taken back, if there is one."""
    for c in claims:
        if "taken_back" in c:
            verdict = alone(c, truth, db)["relationships" if "from" in c else "issues"]
            if (item["id"] if "id" in item else label(item)) in verdict["found"]:
                return "took it back", c["taken_back"], c
    return None


def tried_relationship(item, claims):
    """A claim about this column that didn't count, and why not."""
    mine = [c for c in claims if "from" in c and norm(c["from"]) == norm(item["from"])]
    same = [c for c in mine if norm(c["to"]) == norm(item["to"])]
    for c in same:
        if c["refused"]:
            return "turned down", c["refused"], c
    for c in same:
        if c.get("when"):  # or it would have been found
            return "wrong rows", f"claimed only when {c['when']}", c
    for c in mine:
        if not c["refused"]:
            return "wrong parent", f"recorded as {c['to']}", c
    return None


def tried_issue(item, claims, truth, db):
    """A claim on this table that was after this problem and didn't count, and why not."""
    mine = [c for c in claims if "table" in c and norm(c["table"]) == norm(item["table"])]
    for i, c in enumerate(mine):
        # the same kind of problem on the same table, and never put right
        fixed = any(d["kind"] == c["kind"] and not d["refused"] for d in mine[i + 1:])
        if c["refused"] and c["kind"] == item["kind"] and not fixed:
            return "turned down", c["refused"], c
    for c in mine:
        # a claim that found another problem isn't a failed try at this one
        verdict = alone(c, truth, db)["issues"]
        if c["refused"] or verdict["found"] or verdict["failed"]:
            continue
        rows = {key(row) for row in all_rows(db, c["evidence_query"])}
        if 0 < overlap(rows, expected_rows(db, item)) < MIN_OVERLAP:
            return "wrong rows", (f"it reported {len(rows)} rows, the problem has "
                                  f"{len(item['keys'])}: {c['description']}"), c
    return None


def why_missed(item, claims, look, stopped, truth, db):
    """(cause, detail, where in the trace) for one item of the answer key."""
    kept = [c for c in claims if "taken_back" not in c]
    tried = taken_back(item, claims, truth, db) or (
        tried_relationship(item, kept) if "from" in item else tried_issue(item, kept, truth, db))
    if tried:
        return tried
    if look is None:
        return "never looked", "", {}
    if stopped in LIMITS:
        return "ran out", f"stopped on {stopped}", look
    return "table read, not reported", "", look


def is_about(label, claim):
    """Does this label from score.json name this claim?"""
    if "from" in claim:
        pair, _, when = label.partition(" when ")
        return (tuple(norm(end) for end in pair.split(" -> ")) == claim_id(claim)
                and when == (claim.get("when") or "").strip())
    # a failed issue has the error after its description
    return label.startswith(f"{claim['table']}: {claim['description']}")


def why_false(label, claims, truth, db):
    """(cause, where in the trace) for one false claim, by its label in score.json."""
    c = next(c for c in claims if "taken_back" not in c and is_about(label, c))
    if alone(c, truth, db).get("trapped"):
        return "trap", c
    if c["refused"]:
        return "doesn't hold", c
    known = truth["relationships"] + truth.get("conditional", [])
    if "from" in c and norm(c["from"]) in [norm(r["from"]) for r in known]:
        return "coincidence", c
    return "not in the answer key", c


def judge_rejection(claim, truth, db):
    """Was the verifier right to say no? One of VERDICTS."""
    if "from" in claim:
        # nothing was said about the pair then, only about the condition
        if re.match("the condition|no row .* meets the condition$", claim["refused"]):
            return "right"
        if claim["refused"].endswith("is null in every row"):
            return "empty column"
        if claim.get("when") and "conditional" in alone(claim, truth, db)["relationships"]:
            return "wrong"
        known = truth["relationships"] + truth.get("allowed_relationships", [])
        if claim_id(claim) in [claim_id(r) for r in known]:
            return "wrong"
        return "right" if truth["issues"] else "can't tell"
    if not truth["issues"]:
        return "can't tell"  # a field database, nobody knows all its problems
    issues = alone(claim, truth, db)["issues"]
    return "wrong" if issues["found"] or issues["allowed"] else "right"


def read_run(folder, truth, db):
    """What one run missed, claimed wrongly and had turned down: three lists of dicts."""
    report, result = (json.loads((folder / f"{name}.json").read_text("utf-8"))
                      for name in ("report", "score"))
    events = [json.loads(line) for line in
              (folder / "trace.jsonl").read_text("utf-8").splitlines()]
    system, _, model = folder.parent.name.partition("@")
    claims = read_claims(events, report)

    def row(what, cause, detail, at):
        return {"dataset": folder.parent.parent.name, "system": system, "model": model,
                "folder": folder.relative_to(RESULTS).as_posix(), "what": what, "cause": cause,
                "detail": detail, "step": at.get("step"), "line": at.get("line")}

    if "relationships" in result:
        names = result["relationships"]["missed"] + result["issues"]["missed"]
        false = (result["relationships"]["wrong"] + result["relationships"]["unsupported"]
                 + result["issues"]["failed"] + result["issues"]["unmatched"])
    else:
        # a field test: no issues, and what isn't documented isn't called false
        names, false = result["missed"], []

    # the obfuscated copies are easier to read about under their real names
    real = {new: old for old, new in truth.get("names", {}).get("columns", {}).items()}
    items = {i["id"]: i for i in truth["issues"]}
    items |= {f"{r['from']} -> {r['to']}": r for r in truth["relationships"]}
    missed = []
    for name in names:
        item = items[name]
        table = item["table"] if "table" in item else item["from"].rpartition(".")[0]
        look = last_look(events, system, table)
        what = item.get("description") or " -> ".join(real.get(c, c) for c in name.split(" -> "))
        why = why_missed(item, claims, look, report["run"]["stopped"], truth, db)
        missed.append(row(what, *why) | {"kind": "relationship" if "from" in item else "problem"})
    wrong = []
    for claimed in false:
        cause, at = why_false(claimed, claims, truth, db)
        wrong.append(row(claimed, cause, "", at))
    refused = [row("", judge_rejection(c, truth, db), c["refused"], c)
               for c in claims if c["refused"]]
    return missed, wrong, refused


def counts(rows, runs, causes):
    """A Markdown table: one row per system and model, one column per cause that came up."""
    causes = [c for c in causes if any(r["cause"] == c for r in rows)]
    lines = ["| System | Model | Databases | Runs | Total | " + " | ".join(causes) + " |",
             "|---" * (5 + len(causes)) + "|"]
    for system, model in sorted(runs, key=lambda k: (LLM.index(k[0]), k[1])):
        mine = Counter(r["cause"] for r in rows if (r["system"], r["model"]) == (system, model))
        cells = [system, model, len(set(runs[system, model])), len(runs[system, model]),
                 sum(mine.values()), *(mine[c] for c in causes)]
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    return "\n".join(lines)


def meanings(rows, causes):
    """What the columns of that table mean."""
    return "\n".join(f"- *{cause}*: {meaning}" for cause, meaning in causes.items()
                     if any(r["cause"] == cause for r in rows))


def original(dataset):
    """chinook_seeded and chinook_obf are the same data under different names."""
    return dataset.removesuffix("_seeded").removesuffix("_obf")


def tries(runs, systems):
    """How many runs these systems made: {(database, model): number}."""
    return Counter((original(dataset), model) for (system, model), datasets in runs.items()
                   if system in systems for dataset in datasets)


def by_item(missed, systems):
    """{(database, what): its rows}, one row for each run of these systems that missed it."""
    groups = defaultdict(list)
    for r in missed:
        if r["system"] in systems:
            groups[original(r["dataset"]), r["what"]].append(r)
    return groups


def share(rows, tried, dataset):
    """Who missed it how often: 'Haiku 5.5 20 of 20, Opus 5.6 3 of 3'. A dash if nobody tried."""
    mine = Counter(r["model"] for r in rows)
    return ", ".join(f"{nice(model)} {mine[model]} of {n}" for (where, model), n
                     in sorted(tried.items()) if where == dataset) or "-"


def repeated(missed, runs):
    """What the systems that explore missed in more than one run, the plain agent's first."""
    groups = {name: (tries(runs, systems), by_item(missed, systems))
              for name, systems in EXPLORE.items() if tries(runs, systems)}
    every = by_item(missed, sum(EXPLORE.values(), ()))
    plain = by_item(missed, EXPLORE["agent"])

    lines = [f"| Database | What | {' | '.join(groups)} | Usual cause, with an example |",
             "|---" * (3 + len(groups)) + "|"]
    for item, rows in sorted(every.items(),
                             key=lambda g: (-len(plain.get(g[0], ())), -len(g[1]), g[0])):
        if len(rows) < 2:
            continue
        dataset, what = item
        rows = plain.get(item, rows)
        cause = Counter(r["cause"] for r in rows).most_common(1)[0][0]
        example = next(r for r in rows if r["cause"] == cause)
        detail = f" ({example['detail']})" if example["detail"] else ""
        cells = [dataset, what,
                 *(share(items.get(item, ()), tried, dataset) for tried, items in groups.values()),
                 f"{cause}: {link(example)}{detail}"]
        lines.append("| " + " | ".join(cell(c) for c in cells) + " |")
    return "\n".join(lines)


def many(n, thing):
    return f"{n:,} {thing}" + ("" if n == 1 else "s")


def conclusions(missed, false, refused, runs):
    """What the tables come to, about the agent. Every number and every cause is counted here."""
    def of(system, rows):
        return [r for r in rows if r["system"] == system]

    def runs_of(system):
        return sum(len(datasets) for (s, _), datasets in runs.items() if s == system)

    out = []
    mine = of("agent", missed)
    if mine:
        kinds = Counter(r["kind"] for r in mine)
        model, most = Counter(r["model"] for r in mine).most_common(1)[0]
        cause, n = Counter(r["cause"] for r in mine).most_common(1)[0]
        out.append(f"In {many(runs_of('agent'), 'run')} the agent missed "
                   f"{many(kinds['problem'], 'data problem')} and "
                   f"{many(kinds['relationship'], 'relationship')}. "
                   + (f"{nice(model)} missed {most} of the {len(mine)}, in "
                      f"{many(len(runs['agent', model]), 'run')}. " if most < len(mine) else "")
                   + f"The most common cause, for {n}, is *{cause}*: {MISSED[cause]}.")
    mine = of("agent", refused)
    if mine:
        # the README leaves the field databases out of this number
        field = sum(r["dataset"] in FIELD for r in mine)
        wrongly = sum(r["cause"] == "wrong" for r in mine)
        out.append(f"The verifier turned down {many(len(mine), 'claim')} by the agent, {field} of "
                   f"them on the field databases. {wrongly} of the {len(mine)} "
                   f"{'was' if wrongly == 1 else 'were'} true.")

    # the models don't make the same mistakes, so one count for all of them would hide that
    worst = defaultdict(list)
    for model in sorted({r["model"] for r in of("agent", false)}):
        causes = Counter(r["cause"] for r in of("agent", false) if r["model"] == model)
        cause, n = causes.most_common(1)[0]
        worst[cause].append(f"{nice(model)} ({n} of {causes.total()})")
    if worst:
        out.append(" ".join(f"With {' and '.join(models)} its false claims are most often "
                            f"*{cause}*: {FALSE[cause]}." for cause, models in worst.items()))

    def tried(name, dataset):
        return sum(n for (d, _), n in tries(runs, EXPLORE[name]).items() if d == dataset)

    never = [(len(rows), *item) for item, rows in by_item(missed, EXPLORE["agent"]).items()
             if 1 < len(rows) == tried("agent", item[0])]
    if never:
        n, dataset, what = max(never)
        out.append(f"Of the things in the last table, {len(never)} "
                   f"{'was' if len(never) == 1 else 'were'} missed in every run of the agent, with "
                   f'the verifier or without it, like "{flat(what)}" ({dataset}, {n} runs).')
    if never and runs_of("hybrid"):
        hybrid = by_item(missed, EXPLORE["hybrid"])
        found = sum(len(hybrid[d, what]) < tried("hybrid", d) for _, d, what in never)
        out[-1] += (" `hybrid`, which starts from the profiler's list, found "
                    f"{found} of those at least once.")
    if runs_of("agent_v2"):
        back = sum(r["cause"] == "took it back" for r in of("agent_v2", missed))
        out.append(f"`agent_v2` can take a claim back. In {many(runs_of('agent_v2'), 'run')} it "
                   f"missed {many(len(of('agent_v2', missed)), 'thing')}, {back} of them because "
                   "it took back a claim that was right.")
    return "\n".join(f"- {sentence}" for sentence in out)


def link(row):
    run = row["folder"].rpartition("/run")[2]
    step, line = (f", step {row['step']}", f"#L{row['line']}") if row["line"] else ("", "")
    return f"[{row['system']} run {run}{step}]({row['folder']}/trace.jsonl{line})"


def write():
    missed, false, refused, runs = [], [], [], defaultdict(list)
    for dataset, target in {**DATASETS, **FIELD}.items():
        folders = sorted(path.parent for base in (RESULTS, RESULTS / "field")
                         for path in base.glob(f"{dataset}/*@*/run*/score.json"))
        if not folders:
            continue
        db = connect(str(target))
        db.timeout = PATIENCE
        truth = settle(load_truth(dataset), db)
        for folder in folders:
            system, _, model = folder.parent.name.partition("@")
            runs[system, model].append(dataset)
            for total, new in zip((missed, false, refused), read_run(folder, truth, db)):
                total.extend(new)
        db.close()
    scored = {who: [d for d in datasets if d not in FIELD] for who, datasets in runs.items()}
    blind = [r for r in missed if r["system"] == "names_only"]
    seeing = [r for r in missed if r["system"] != "names_only"]
    text = TEXT.format(
        conclusions=conclusions(missed, false, refused, runs),
        blind=len(blind), unseen=sum(r["cause"] == "never looked" for r in blind),
        missed=counts(seeing, {k: v for k, v in runs.items() if k[0] != "names_only"}, MISSED),
        why_missed=meanings(seeing, MISSED),
        false=counts(false, scored, FALSE), why_false=meanings(false, FALSE),
        refused=counts(refused, runs, VERDICTS), verdicts=meanings(refused, VERDICTS),
        repeated=repeated(missed, runs))
    (RESULTS / "MISSES.md").write_text(text, "utf-8")
    return text


TEXT = """\
# What the LLM systems got wrong, and why

{conclusions}

Built by `python -m schema_archaeology.misses` from the traces in this folder, the lines above
too. Every miss and every false claim gets one cause, by the rules in
[misses.py](../schema_archaeology/misses.py). The systems didn't all run on the same databases,
so compare the causes within a row, not the totals between rows. A cause that never came up has
no column.

## What was missed

`names_only` isn't in this table. It gets the table names and can't look at anything, so {unseen:,}
of its {blind:,} misses would only say *never looked*.

{missed}

{why_missed}

*Read* is one query or one sample. It doesn't mean that the bad rows were ever on the screen.

## What was claimed and is false

The two field databases aren't in this table, because nobody has a full answer key for them.

{false}

{why_false}

## What the verifier turned down

{refused}

{verdicts}

For agent_unverified these are the claims the verifier would have turned down, had it been on.

## What the agents miss more than once

How many of its runs on that database missed it, for each model. `agent` counts the runs without
the verifier too. `hybrid` is apart because it starts from the profiler's list, so what it finds
it didn't always find by itself. The cause is the one that most of the agent's misses have, or
the others' if the agent never missed it.

{repeated}
"""


if __name__ == "__main__":
    print(write())
