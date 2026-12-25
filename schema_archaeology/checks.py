"""Turn a report into checks that keep watching the data after the agent is gone.

    schema-archaeology DB checks run/report.json -o checks/
    schema-archaeology DB check checks/

The first command writes one .sql file per confirmed finding. Each query
returns only bad rows, so no rows means all is well. It also writes checks.json
with the rows that were bad at that moment. The second runs the files again and
fails only on bad rows that aren't in that list. Old databases always have some,
and a check that fails from the first day gets switched off.

A row is known by its primary key, or by all its values if it has none.
"""

import json
import re
import sqlite3
from pathlib import Path

from .db import QueryError, SQLiteDB, quote
from .verify import ALL_ROWS, find_table, key, resolve, sql_name

MAX_SHOWN = 10  # new rows named on a check's line


def missing_parents(db, claim):
    """Rows whose value doesn't exist in the column it refers to."""
    child, column = resolve(db, claim["from"])
    parent, parent_column = resolve(db, claim["to"])
    pk = db.describe_table(child)["primary_key"] or [column]
    # The a. and b. matter. SQLite reads a bare "name" as the text 'name' when
    # there is no such column, so a dropped column would go unnoticed.
    columns = ", ".join(f"a.{quote(c)}" for c in dict.fromkeys(pk + [column]))
    rows, when = sql_name(db, child), claim.get("when", "")
    if when:
        # in its own SELECT, because the parent can have columns of the same name
        rows = f"(SELECT * FROM {rows} WHERE ({when}))"
    sql = (f"SELECT {columns}\n"
           f"FROM {rows} a\n"
           f"LEFT JOIN {sql_name(db, parent)} b ON b.{quote(parent_column)} = a.{quote(column)}\n"
           f"WHERE a.{quote(column)} IS NOT NULL AND b.{quote(parent_column)} IS NULL")
    return {"name": f"{child} {column}", "sql": sql, "key_columns": len(pk),
            "about": f"Every {child}.{column} should exist in {parent}.{parent_column}"
                     + (f" when {when}." if when else ".")}


def repeated_keys(db, table, column):
    sql = (f"SELECT a.{quote(column)}\nFROM {sql_name(db, table)} a\n"
           f"WHERE a.{quote(column)} IS NOT NULL\n"
           f"GROUP BY a.{quote(column)}\nHAVING count(*) > 1")
    return {"name": f"{table} {column} unique", "sql": sql, "key_columns": 1,
            "about": f"{table}.{column} should be unique, other tables refer to it."}


def from_report(db, report):
    """The checks a report's confirmed findings turn into."""
    # agent_unverified keeps claims the verifier would have refused
    confirmed = [r for r in report["relationships"] if "would_reject" not in r]
    checks = [missing_parents(db, r) for r in confirmed]
    for table, column in dict.fromkeys(resolve(db, r["to"]) for r in confirmed):
        # the database itself already refuses repeats in a declared key
        if db.describe_table(table)["primary_key"] != [column]:
            checks.append(repeated_keys(db, table, column))
    queries = {q["id"]: q["sql"] for q in report["queries"]}
    for issue in report["issues"]:
        if "would_reject" in issue:
            continue
        table = find_table(db, issue["table"])
        if table is None:
            raise QueryError(f"no such table: {issue['table']}")
        checks.append({"name": f"{table} {issue['description']}",
                       "sql": queries[issue["evidence"]].strip().rstrip(";"),
                       "key_columns": len(db.describe_table(table)["primary_key"]) or None,
                       "about": f"{table}: {issue['description']}"})
    return checks


def bad_rows(db, sql, key_columns):
    """The keys of the rows a check returns, as they look after a trip through JSON."""
    if isinstance(db, SQLiteDB) and hasattr(db.conn, "setconfig"):  # new in Python 3.12
        # the model's own queries can hold a bare "name" too, see missing_parents
        db.conn.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, False)
    rows = db.run_select(sql, limit=ALL_ROWS, cap=ALL_ROWS)["rows"]
    keys = {tuple(json.loads(json.dumps(key(row[:key_columns]), default=str))) for row in rows}
    # by type first, because text and numbers can't be compared
    return sorted(keys, key=lambda k: [(type(v).__name__, v) for v in k])


def write_checks(db, report, folder):
    """Write the files. Returns how many checks there are."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    index = []
    for i, check in enumerate(from_report(db, report), 1):
        slug = re.sub(r"\W+", "_", check["name"].lower())[:50].strip("_")
        known = bad_rows(db, check["sql"], check["key_columns"])
        # the model wrote the description, a line break in it must not end the comment
        about = "\n".join(f"-- {line}" for line in check["about"].splitlines())
        text = f"{about}\n-- Returns the bad rows. There were {len(known)} when this was written.\n"
        file = f"{i:02}_{slug}.sql"
        # no ; at the end, so a query can also be pasted into a dbt test
        (folder / file).write_text(f"{text}{check['sql']}\n", "utf-8")
        index.append({"file": file, "key_columns": check["key_columns"], "known": known})
    (folder / "checks.json").write_text(json.dumps(index, indent=1), "utf-8")
    return len(index)


def show(row):
    return str(row[0]) if len(row) == 1 else f"({', '.join(map(str, row))})"


def run_checks(db, folder):
    """Print a line per check. Returns 0, 1 for new bad rows, 2 if a check can't run."""
    folder = Path(folder)
    index = json.loads((folder / "checks.json").read_text("utf-8"))
    width = max((len(check["file"]) for check in index), default=0)
    worst = 0
    for check in index:
        known = {tuple(row) for row in check["known"]}
        try:
            rows = bad_rows(db, (folder / check["file"]).read_text("utf-8"), check["key_columns"])
        except (QueryError, FileNotFoundError) as e:
            worst = 2
            print(f"{check['file']:{width}}  can't run: {str(e).splitlines()[0]}")
            continue
        new = [show(row) for row in rows if row not in known]
        result = "ok"
        if new:
            worst = max(worst, 1)
            more = f" and {len(new) - MAX_SHOWN} more" if len(new) > MAX_SHOWN else ""
            result = (f"{len(new)} new row{'s' if len(new) > 1 else ''}: "
                      f"{', '.join(new[:MAX_SHOWN])}{more}")
        if len(rows) > len(new):
            result += f" ({len(rows) - len(new)} known)"
        print(f"{check['file']:{width}}  {result}")
    return worst
