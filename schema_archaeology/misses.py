"""Why did a run miss what it missed? Sorts every miss and false claim by cause.

    python -m schema_archaeology.misses        # writes results/MISSES.md

A score says how much an LLM system missed. This says why, by rule, from the
files each run left behind. No model and no person judges anything here. The
databases have to be running, because the scorer's own code is used to see
which rows a claim was about.

Every missed item gets one cause, the first that applies:

    turned down                 it was claimed and the verifier said no
    wrong rows                  an issue was reported with less than half its rows right
    wrong parent                the column was recorded as pointing somewhere else
    never looked                no query or sample touched its table
    ran out                     the run hit a limit
    looked and didn't say       the table was queried, and nothing was claimed, or it
                                was claimed and taken back (only agent_v2 can)

and so does every false claim:

    trap                        it looks wrong and the database says why it isn't
    doesn't hold                the verifier's check fails (only without the verifier)
    coincidence                 the values fit, but the column belongs to another key
    not in the answer key       it holds, but nobody planted or allowed it
"""

import json
import re
from collections import Counter, defaultdict

from .db import SQLiteDB, connect
from .evaluate import DATASETS, LLM, RESULTS
from .fieldtest import FIELD
from .score import (MIN_OVERLAP, all_rows, expected_rows, label, load_truth, norm, overlap,
                    score)
from .verify import key

MISSED = ["turned down", "wrong rows", "wrong parent", "never looked", "ran out",
          "looked and didn't say"]
FALSE = ["trap", "doesn't hold", "coincidence", "not in the answer key"]
VERDICTS = ["right", "wrong", "empty column", "can't tell"]
ONE_CALL = ("names_only", "single_shot")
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


def why_missed(item, claims, look, stopped, truth, db):
    """(cause, detail, where in the trace) for one item of the answer key."""
    taken_back = [c for c in claims if "taken_back" in c]
    claims = [c for c in claims if "taken_back" not in c]
    if "from" in item:
        mine = [c for c in claims if "from" in c and norm(c["from"]) == norm(item["from"])]
        for c in mine:
            if c["refused"] and norm(c["to"]) == norm(item["to"]):
                return "turned down", c["refused"], c
        for c in mine:
            if not c["refused"]:
                return "wrong parent", f"recorded as {c['to']}", c
    else:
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
    for c in taken_back:
        verdict = alone(c, truth, db)["relationships" if "from" in c else "issues"]
        if (item["id"] if "id" in item else label(item)) in verdict["found"]:
            return "looked and didn't say", f"claimed and taken back: {c['taken_back']}", c
    if look is None:
        return "never looked", "", {}
    if stopped in LIMITS:
        return "ran out", f"stopped on {stopped}", look
    return "looked and didn't say", "", look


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
    if "from" in c and norm(c["from"]) in [norm(r["from"]) for r in truth["relationships"]]:
        return "coincidence", c
    return "not in the answer key", c


def judge_rejection(claim, truth, db):
    """Was the verifier right to say no? Right means the claim isn't in the answer key."""
    if "from" in claim:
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
        missed.append(row(what, *why_missed(item, claims, look, report["run"]["stopped"],
                                            truth, db)))
    wrong = []
    for label in false:
        cause, at = why_false(label, claims, truth, db)
        wrong.append(row(label, cause, "", at))
    refused = [row("", judge_rejection(c, truth, db), c["refused"], c)
               for c in claims if c["refused"]]
    return missed, wrong, refused


def counts(rows, runs, causes):
    """A Markdown table: one row per system and model, one column per cause."""
    lines = ["| System | Model | Databases | Runs | Total | " + " | ".join(causes) + " |",
             "|---" * (5 + len(causes)) + "|"]
    for system, model in sorted(runs, key=lambda k: (LLM.index(k[0]), k[1])):
        mine = Counter(r["cause"] for r in rows if (r["system"], r["model"]) == (system, model))
        lines.append(f"| {system} | {model} | {len(set(runs[system, model]))} | "
                     f"{len(runs[system, model])} | {sum(mine.values())} | "
                     + " | ".join(str(mine[c]) for c in causes) + " |")
    return "\n".join(lines)


def original(dataset):
    """chinook_seeded and chinook_obf are the same data under different names."""
    return dataset.removesuffix("_seeded").removesuffix("_obf")


def repeated(missed, runs):
    """What the agents missed in more than one run, most often first."""
    tried, groups = Counter(), defaultdict(list)
    for (system, model), datasets in runs.items():
        if system not in ONE_CALL:
            tried.update((original(dataset), model) for dataset in datasets)
    for r in missed:
        if r["system"] not in ONE_CALL:
            groups[original(r["dataset"]), r["what"]].append(r)

    lines = ["| Missed | Database | What | By model | Usual cause, with an example |",
             "|---|---|---|---|---|"]
    for (dataset, what), rows in sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])):
        if len(rows) < 2:
            continue
        models = Counter(r["model"] for r in rows)
        cause = Counter(r["cause"] for r in rows).most_common(1)[0][0]
        example = next(r for r in rows if r["cause"] == cause)
        detail = f" ({example['detail']})" if example["detail"] else ""
        lines.append(
            f"| {len(rows)} | {dataset} | {what} | "
            + ", ".join(f"{model.removeprefix('claude-')} {n} of {tried[dataset, model]}"
                        for model, n in sorted(models.items()))
            + f" | {cause}: {link(example)}{detail.replace('|', '/')} |")
    return "\n".join(lines)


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
        truth = settle(load_truth(dataset), db)
        for folder in folders:
            system, _, model = folder.parent.name.partition("@")
            runs[system, model].append(dataset)
            for total, new in zip((missed, false, refused), read_run(folder, truth, db)):
                total.extend(new)
        db.close()
    scored = {who: [d for d in datasets if d not in FIELD] for who, datasets in runs.items()}
    text = TEXT.format(missed=counts(missed, runs, MISSED), false=counts(false, scored, FALSE),
                       refused=counts(refused, runs, VERDICTS), repeated=repeated(missed, runs))
    (RESULTS / "MISSES.md").write_text(text, "utf-8")
    return text


TEXT = """\
# What the LLM systems got wrong, and why

Built by `python -m schema_archaeology.misses` from the traces in this folder. Every miss and
every false claim gets one cause, decided by the rules at the top of
[misses.py](../schema_archaeology/misses.py). The systems didn't all run on the same databases,
so compare the causes within a row, not the totals between rows.

## What was missed

{missed}

## What was claimed and is false

The two field databases aren't in this table, because nobody has a full answer key for them.

{false}

## What the verifier turned down

*right*: the claim isn't in the answer key. *wrong*: it is. *empty column*: the referring column
is null in every row, so the data can't say either way. *can't tell*:
a claim about a field database that its owners' documentation doesn't settle. For
agent_unverified these are the claims the verifier would have turned down, had it been on.

{refused}

## What the agents miss more than once

The systems that explore, over all their runs. *Looked and didn't say* means the table was
queried. It doesn't mean the bad rows were ever on the screen.

{repeated}
"""


if __name__ == "__main__":
    print(write())
