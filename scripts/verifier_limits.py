"""How much does the relationship check prove? Try every pair and count.

For each database this asks the verifier about every column against every
single-column primary key, the way a system with no judgement would. A pair it
accepts is one where the claim is possible: the values fit. The answer key says
which of those are true. The gap between the two is what the verifier can't do.

Writes results/VERIFIER.md. Needs the benchmark databases, takes about a minute.
"""

from pathlib import Path

from schema_archaeology.db import connect
from schema_archaeology.evaluate import DATASETS
from schema_archaeology.score import load_truth
from schema_archaeology.verify import check_relationship

OUT = Path(__file__).resolve().parent.parent / "results" / "VERIFIER.md"
NAMES = ["heldout", "chinook_obf", "sakila_obf", "merged"]


def count_pairs(db, truth):
    """(pairs tried, pairs the verifier accepts, accepted pairs that are true)."""
    tables = [db.describe_table(t["name"]) for t in db.list_tables() if t["type"] == "table"]
    columns = [f"{t['name']}.{c['name']}" for t in tables for c in t["columns"]]
    keys = [f"{t['name']}.{t['primary_key'][0]}" for t in tables if len(t["primary_key"]) == 1]
    pairs = [(column, key) for column in columns for key in keys if column != key]
    accepted = [pair for pair in pairs if check_relationship(db, *pair).ok]
    real = {(r["from"], r["to"]) for r in truth["relationships"]}
    return len(pairs), len(accepted), len(real.intersection(accepted))


def main():
    lines = ["| Database | Pairs tried | Accepted by the verifier | Of those, true |",
             "|---|---|---|---|"]
    for name in NAMES:
        db = connect(DATASETS[name])
        tried, accepted, true = count_pairs(db, load_truth(name))
        db.close()
        lines.append(f"| {name} | {tried:,} | {accepted:,} | {true} |")
        print(lines[-1], flush=True)
    OUT.write_text("\n".join(lines) + "\n", "utf-8")


if __name__ == "__main__":
    main()
