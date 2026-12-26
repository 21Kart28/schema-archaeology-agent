"""A profiler with no LLM in it: the baseline the agent has to beat.

It never looks at a table or column name. It only measures the data, so it
does exactly as well on a database with meaningless names as on a tidy one.

Relationships: try every column against every key of a compatible type and keep
the pairs where the values fit (the same check the verifier runs). A column that
fits several parents keeps the one it covers best.

Issues: generic checks that need no understanding of the data. Orphans, repeated
values in columns that are otherwise unique, blank and padded text, dates in the
future, and rows that break a rule nearly every other row follows. They're in
profiler_issues.py.

What it can't do is anything that needs meaning: that a playlist should have
tracks in it, or that a customer's payment belongs on that customer's rental.
"""

import sys

from .db import Database, QueryError, quote
from .profiler_issues import find_issues
from .tools import Toolbox
from .verify import ALL_ROWS, check_relationship, sql_name

# A child column must use at least this share of the parent's keys. Without it
# any small number (a quantity, a rating) "fits" every id column that starts
# at 1.
MIN_COVERAGE = 0.25


def family(type_):
    """Group column types into the few kinds the checks care about."""
    t = type_.lower()
    if "int" in t or t in ("serial", "bigserial"):
        return "int"
    if "char" in t or "text" in t or t == "clob":
        return "text"
    if "date" in t or "timestamp" in t:
        return "date"
    if any(word in t for word in ("numeric", "decimal", "real", "double", "float", "money")):
        return "number"
    if t == "uuid":
        return "uuid"  # a key type. No check on values applies to it
    return "other"


def column_stats(db, table):
    """Row counts for every column of a table, in one query."""
    info = db.describe_table(table)
    t = sql_name(db, table)
    # A column the role may not read can't be counted, and one of them in the query
    # would lose the whole table. It gets no row here, so no check looks at it.
    readable = [col for col in info["columns"] if col["name"] not in info.get("not_readable", [])]
    parts = ["count(*)"]
    for col in readable:
        c = quote(col["name"])
        # json can't be compared, so one such column would fail the count for the whole
        # table. No check uses the distinct count of a column of family "other"
        distinct = "0" if family(col["type"]) == "other" else f"count(DISTINCT {c})"
        parts += [f"count({c})", distinct]
    try:
        row = db.run_select(f"SELECT {', '.join(parts)} FROM {t}")["rows"][0]
    except QueryError as e:
        # A table too big for the time limit, or one this login may not read. Said out
        # loud, or the report would show a table with nothing wrong in it.
        print(f"left out: {table}: its columns couldn't be counted ({str(e).splitlines()[0]})",
              file=sys.stderr)
        return info, []
    columns = []
    pk = info["primary_key"]
    for i, col in enumerate(readable):
        filled, distinct = row[1 + 2 * i], row[2 + 2 * i]
        columns.append(
            {
                "table": table,
                "name": col["name"],
                "family": family(col["type"]),
                "rows": row[0],
                "filled": filled,
                "distinct": distinct,
                "unique": row[0] > 1 and filled == row[0] == distinct,
                # The table's one-column primary key. None if none was declared,
                # and then any unique column can be the key.
                "key": pk == [col["name"]] if pk else None,
            }
        )
    return info, columns


def best_parents(db, child, parents):
    """The parents this column's values fit best: [(coverage, parent, stats)].

    Best is most of the parent's keys used, then fewest orphans. Parents that
    tie on both are all kept, the data can't split them.
    """
    best, best_fit = [], None
    for parent in parents:
        if parent["family"] != child["family"]:
            continue
        verdict = check_relationship(
            db, f"{child['table']}.{child['name']}", f"{parent['table']}.{parent['name']}"
        )
        if not verdict.ok:
            continue
        coverage = min(1, child["distinct"] / parent["distinct"])
        if coverage < MIN_COVERAGE:
            continue
        fit = (coverage, -verdict.stats["orphans"])
        if best_fit is None or fit > best_fit:
            best, best_fit = [], fit
        if fit == best_fit:
            best.append((coverage, parent, verdict.stats))
    return best


def find_relationships(db, columns):
    """Every column whose values fit another table's key, with that key."""
    possible = [c for c in columns if c["family"] in ("int", "text", "uuid")]
    keys = [c for c in possible if c["key"] or (c["key"] is None and c["unique"])]
    # A reference can also point at a unique column that isn't the declared key,
    # like a country code. Those are only tried when no key fits: letting them
    # compete takes Sakila from F1 0.60 to 0.47, all of it coincidences.
    others = [c for c in possible if c["unique"] and c not in keys]
    found = []
    for child in possible:
        if child["unique"] or child["filled"] == 0:
            continue
        for coverage, parent, stats in (best_parents(db, child, keys)
                                        or best_parents(db, child, others)):
            found.append(
                {
                    "from": f"{child['table']}.{child['name']}",
                    "to": f"{parent['table']}.{parent['name']}",
                    "coverage": round(coverage, 2),
                    "orphans": stats["orphans"],
                }
            )
    return found


def profile(db: Database) -> dict:
    """Run every check. Returns {"relationships": [...], "issues": [...]}."""
    tables = [t["name"] for t in db.list_tables() if t["type"] == "table"]
    described = [column_stats(db, table) for table in tables]
    columns = [col for _, cols in described for col in cols]
    by_table = {info["name"]: cols for info, cols in described}
    relationships = find_relationships(db, columns)
    issues = []
    for info, cols in described:
        seen = set()
        for kind, text, query in find_issues(db, info, cols, relationships, by_table):
            # A duplicated row repeats in every column, and one wrong total can
            # break two rules. Report those rows once.
            try:
                rows = frozenset(db.run_select(query, limit=ALL_ROWS, cap=ALL_ROWS)["rows"])
            except QueryError as e:
                # too slow on a big table. That costs this finding, not all the others
                print(f"left out: {info['name']}: {text} ({e})", file=sys.stderr)
                continue
            if kind in ("duplicate", "mismatch") and rows in seen:
                continue
            seen.add(rows)
            issues.append({"table": info["name"], "kind": kind, "description": text,
                           "evidence_query": query, "rows": len(rows)})
    return {"relationships": relationships, "issues": issues}


def run_profiler(db):
    """The profiler as a system: its claims go through the same record tools."""
    box = Toolbox(db)
    found = profile(db)
    for rel in found["relationships"]:
        box.call("record_relationship", {"from_column": rel["from"], "to_column": rel["to"]})
    for issue in found["issues"]:
        box.call("record_issue", {k: issue[k] for k in
                                  ("table", "kind", "description", "evidence_query")})
    return box.report


def hints(found):
    """The profiler's output as text, for the hybrid agent's first message."""
    lines = [
        "A profiler that only measures the data (it understands nothing about meaning) "
        "suggests the candidates below. Some are coincidences. Check each one, record "
        "the ones that hold, then spend the rest of your steps on what a profiler "
        "can't see.",
        "",
        "Candidate relationships:",
    ]
    for rel in found["relationships"]:
        lines.append(f"- {rel['from']} -> {rel['to']} (uses {rel['coverage']:.0%} of the keys, "
                     f"{rel['orphans']} orphans)")
    lines += ["", "Candidate issues:"]
    for issue in found["issues"]:
        lines.append(f"- {issue['table']}: {issue['description']} ({issue['rows']} rows). "
                     f"Query: {issue['evidence_query']}")
    return "\n".join(lines)
