"""A profiler with no LLM in it: the baseline the agent has to beat.

It never looks at a table or column name. It only measures the data, so it
does exactly as well on a database with meaningless names as on a tidy one.

Relationships: try every column against every unique column of a compatible
type and keep the pairs where the values fit (the same check the verifier
runs). Then a column that fits several parents keeps the one it covers best.

Issues: a handful of generic checks that need no understanding of the data.
Orphans, repeated values in columns that are otherwise unique, blank and padded
text, the odd zero or negative in a positive column, dates in the future, and
pairs of dates that are in the same order in nearly every row.

What it can't do is anything that needs meaning: a total that should equal the
sum of another table's rows, or an email with no @ in it.
"""

from .db import PostgresDB, QueryError, quote
from .tools import Toolbox
from .verify import ALL_ROWS, check_relationship, sql_name

# A child column must use at least this share of the parent's keys. Without it
# any small number (a quantity, a rating) "fits" every id column that starts
# at 1.
MIN_COVERAGE = 0.25
# A column counts as nearly unique above this share of distinct values.
NEARLY_UNIQUE = 0.95
# "Rare" for the bad value checks: at most this share of the rows.
RARE = 0.02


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
    return "other"


def column_stats(db, table):
    """Row counts for every column of a table, in one query."""
    info = db.describe_table(table)
    t = sql_name(db, table)
    parts = ["count(*)"]
    for col in info["columns"]:
        c = quote(col["name"])
        parts += [f"count({c})", f"count(DISTINCT {c})"]
    try:
        row = db.run_select(f"SELECT {', '.join(parts)} FROM {t}")["rows"][0]
    except QueryError:
        return info, []  # a type that can't be counted, like json
    columns = []
    pk = info["primary_key"]
    for i, col in enumerate(info["columns"]):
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
                # What a foreign key can point at: the table's one-column
                # primary key, or any unique column if no key was declared.
                "key": pk == [col["name"]] if pk else None,
            }
        )
    return info, columns


def find_relationships(db, columns):
    """Every (child, parent, stats) where the child's values fit the parent."""
    parents = [c for c in columns if c["family"] in ("int", "text")
               and (c["key"] or (c["key"] is None and c["unique"]))]
    best = {}
    for child in columns:
        if child["unique"] or child["filled"] == 0 or child["family"] not in ("int", "text"):
            continue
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
            key = (child["table"], child["name"])
            # best fit: most of the parent's keys used, then fewest orphans.
            # Parents that tie on both are all kept, the data can't split them.
            fit = (coverage, -verdict.stats["orphans"])
            if key not in best or fit > best[key][0]:
                best[key] = (fit, [(parent, verdict)])
            elif fit == best[key][0]:
                best[key][1].append((parent, verdict))
    found = []
    for (table, name), ((coverage, _), fits) in best.items():
        for parent, verdict in fits:
            found.append(
                {
                    "from": f"{table}.{name}",
                    "to": f"{parent['table']}.{parent['name']}",
                    "coverage": round(coverage, 2),
                    "orphans": verdict.stats["orphans"],
                }
            )
    return found


def find_issues(db, info, columns, relationships):
    """Candidate issues for one table: (kind, description, query)."""
    table = info["name"]
    if not info["primary_key"] or not columns:
        return []
    t = sql_name(db, table)
    pk = ", ".join(quote(c) for c in info["primary_key"])
    postgres = isinstance(db, PostgresDB)
    now = "now()" if postgres else "datetime('now')"
    found = []

    def count(where):
        try:
            return db.run_select(f"SELECT count(*) FROM {t} WHERE {where}")["rows"][0][0]
        except QueryError:
            return 0

    for rel in relationships:
        child, child_col = rel["from"].rsplit(".", 1)
        parent, parent_col = rel["to"].rsplit(".", 1)
        if child == table and rel["orphans"]:
            c = quote(child_col)
            where = (
                f"{c} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {sql_name(db, parent)} p "
                f"WHERE p.{quote(parent_col)} = {t}.{c})"
            )
            found.append(("orphan", f"{child_col} points at rows missing from {parent}", where))

    for col in columns:
        c = quote(col["name"])
        rows, filled = col["rows"], col["filled"]
        if col["family"] == "text":
            if count(f"{c} != trim({c})"):
                found.append(("bad_value", f"{col['name']} is blank or padded with spaces",
                              f"{c} != trim({c})"))
            if (filled >= 10 and not col["unique"]
                    and NEARLY_UNIQUE <= col["distinct"] / filled < 1):
                where = (f"{c} IN (SELECT {c} FROM {t} GROUP BY {c} HAVING count(*) > 1)")
                found.append(("duplicate", f"{col['name']} is nearly unique but some values repeat",
                              where))
        if col["family"] in ("int", "number") and not col["unique"]:
            if 0 < count(f"{c} <= 0") <= RARE * rows:
                found.append(("bad_value", f"{col['name']} is zero or negative in a few rows",
                              f"{c} <= 0"))
        if col["family"] == "date":
            if 0 < count(f"{c} > {now}") <= RARE * rows:
                found.append(("bad_value", f"{col['name']} is in the future", f"{c} > {now}"))

    dates = [col for col in columns if col["family"] == "date"]
    for a in dates:
        for b in dates:
            ca, cb = quote(a["name"]), quote(b["name"])
            both = count(f"{ca} IS NOT NULL AND {cb} IS NOT NULL")
            if a is b or both < 20:
                continue
            if 0 < count(f"{ca} > {cb}") <= RARE * both:
                found.append(("bad_value", f"{a['name']} is after {b['name']} in a few rows",
                              f"{ca} > {cb}"))

    return [(kind, text, f"SELECT {pk} FROM {t} WHERE {where}") for kind, text, where in found]


def profile(db):
    """Run every check. Returns {"relationships": [...], "issues": [...]}."""
    tables = [t["name"] for t in db.list_tables() if t["type"] == "table"]
    described = [column_stats(db, table) for table in tables]
    columns = [col for _, cols in described for col in cols]
    relationships = find_relationships(db, columns)
    issues = []
    for info, cols in described:
        seen = set()
        for kind, text, query in find_issues(db, info, cols, relationships):
            # a duplicated row repeats in every column, report those rows once
            rows = frozenset(db.run_select(query, limit=ALL_ROWS, cap=ALL_ROWS)["rows"])
            if kind == "duplicate" and rows in seen:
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
