"""How much does the relationship check prove? Two counts, no model.

1. For each database this asks the verifier about every column against every
   single-column primary key, the way a system with no judgement would. A pair it
   accepts is one where the claim is possible: the values fit. The answer key says
   which of those are true. The gap between the two is what the verifier can't do.

2. For every relationship the agent got accepted in its recorded runs, this counts
   the other keys that the same values fit as well. Where none fits, a pass says a
   lot. Where many fit, it says little, and the answer key shows how often the
   model was right all the same.

Writes results/VERIFIER.md. Needs the benchmark databases, takes about a minute.
"""

import json
from pathlib import Path

from schema_archaeology.db import connect
from schema_archaeology.evaluate import DATASETS, RESULTS, nice
from schema_archaeology.llm import PRICES
from schema_archaeology.rivals import Keys, find_rivals
from schema_archaeology.score import load_truth, norm
from schema_archaeology.verify import check_relationship

OUT = Path(__file__).resolve().parent.parent / "results" / "VERIFIER.md"
NAMES = ["heldout", "chinook_obf", "sakila_obf", "merged"]
# the five that no model can know by heart
CLAIMED_ON = ["heldout", "merged", "fresh", "chinook_obf", "sakila_obf"]
# other keys that fit: title, from, up to
BUCKETS = [("none", 0, 0), ("1 to 4", 1, 4), ("5 or more", 5, 10**9)]

TEXT = """\
# What an accepted relationship proves

Written by `python scripts/verifier_limits.py`. No model is called.

## Every pair, tried

Every column against every single-column primary key. The verifier accepts a pair when the
values fit, so most of what it accepts is coincidence.

{pairs}

## The claims the agent made

Every relationship that `agent` got accepted in its {runs} runs on {databases},
by the number of other unique columns that the same values fit as well
([`rivals.py`](../schema_archaeology/rivals.py)). False means that the pair isn't in the answer
key. A model's column has its false claims and all its claims. The same pair is claimed in
many runs, so the last two columns count each pair once.

{rivals}

The fewer other keys fit, the more a pass says. With five or more, it is the model's judgement
that the table shows, not the verifier's.
"""


def count_pairs(db, truth):
    """(pairs tried, pairs the verifier accepts, accepted pairs that are true)."""
    tables = [db.describe_table(t["name"]) for t in db.list_tables() if t["type"] == "table"]
    columns = [f"{t['name']}.{c['name']}" for t in tables for c in t["columns"]]
    keys = [f"{t['name']}.{t['primary_key'][0]}" for t in tables if len(t["primary_key"]) == 1]
    pairs = [(column, key) for column in columns for key in keys if column != key]
    accepted = [pair for pair in pairs if check_relationship(db, *pair).ok]
    real = {(r["from"], r["to"]) for r in truth["relationships"]}
    return len(pairs), len(accepted), len(real.intersection(accepted))


def claims(name):
    """The agent's accepted relationships on one database, and how many runs they are from.

    One dict per claim: the model, the pair, how many other keys fit, and whether the
    answer key has the pair.
    """
    db = connect(DATASETS[name])
    keys = Keys(db)
    while keys.to_read:  # read() stops after a few seconds, for the agent's sake
        keys.read()
    assert not keys.unreadable, keys.unreadable
    real = {(norm(r["from"]), norm(r["to"])) for r in load_truth(name)["relationships"]}
    fits, found = {}, []
    reports = sorted(RESULTS.glob(f"{name}/agent@*/run*/report.json"))
    for path in reports:
        model = path.parent.parent.name.partition("@")[2]
        for claim in json.loads(path.read_text("utf-8"))["relationships"]:
            pair = (claim["from"], claim["to"])
            if pair not in fits:
                rivals, complete = find_rivals(keys, claim)
                assert complete, pair  # a search that ran out of time would count as "none"
                fits[pair] = len(rivals)
            found.append({"model": model, "pair": (name, *pair), "rivals": fits[pair],
                          "true": (norm(pair[0]), norm(pair[1])) in real})
    db.close()
    return found, len(reports)


def rivals_table(found):
    models = [model for model in reversed(PRICES) if any(c["model"] == model for c in found)]
    lines = ["| Other keys that fit | Accepted claims | False | "
             + " | ".join(nice(model) for model in models)
             + " | Different pairs | False pairs |",
             "|---|---|---|" + "---|" * (len(models) + 2)]
    for title, low, high in BUCKETS:
        mine = [c for c in found if low <= c["rivals"] <= high]
        by_model = [[c for c in mine if c["model"] == model] for model in models]
        pairs = {c["pair"]: c["true"] for c in mine}
        lines.append(
            f"| {title} | {len(mine):,} | {false(mine)} | "
            + " | ".join(f"{false(theirs)} of {len(theirs):,}" for theirs in by_model)
            + f" | {len(pairs)} | {sum(not true for true in pairs.values())} |")
    return "\n".join(lines)


def false(found):
    return sum(not c["true"] for c in found)


def main():
    lines = ["| Database | Pairs tried | Accepted by the verifier | Of those, true |",
             "|---|---|---|---|"]
    for name in NAMES:
        db = connect(DATASETS[name])
        tried, accepted, true = count_pairs(db, load_truth(name))
        db.close()
        lines.append(f"| {name} | {tried:,} | {accepted:,} | {true} |")
        print(lines[-1], flush=True)
    found, runs = [], 0
    for name in CLAIMED_ON:
        new, n = claims(name)
        found, runs = found + new, runs + n
    text = TEXT.format(pairs="\n".join(lines), runs=runs, rivals=rivals_table(found),
                       databases=", ".join(CLAIMED_ON[:-1]) + " and " + CLAIMED_ON[-1])
    OUT.write_text(text, "utf-8")
    print(rivals_table(found))


if __name__ == "__main__":
    main()
