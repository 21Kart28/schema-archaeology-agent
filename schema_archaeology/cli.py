import argparse
import sys

import psycopg

from .db import MAX_ROWS, QueryError, connect

MAX_WIDTH = 40


def cell(value):
    text = "NULL" if value is None else " ".join(str(value).split())
    return text if len(text) <= MAX_WIDTH else text[: MAX_WIDTH - 3] + "..."


def print_rows(columns, rows):
    table = [list(columns)] + [[cell(v) for v in row] for row in rows]
    widths = [max(len(v) for v in col) for col in zip(*table)]
    table.insert(1, ["-" * w for w in widths])
    for row in table:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths)).rstrip())


def print_result(result):
    print_rows(result["columns"], result["rows"])
    if result["truncated"]:
        print(f"(first {len(result['rows'])} rows)")


def print_table(table):
    print_rows(
        ["column", "type", "nullable"],
        [
            (c["name"], c["type"], "yes" if c["nullable"] else "no")
            for c in table["columns"]
        ],
    )
    if table["primary_key"]:
        print(f"\nprimary key: {', '.join(table['primary_key'])}")
    if table["foreign_keys"]:
        print("\nforeign keys:")
    for fk in table["foreign_keys"]:
        cols, ref_cols = ", ".join(fk["columns"]), ", ".join(fk["ref_columns"])
        print(f"  {cols} -> {fk['ref_table']} ({ref_cols})")


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="schema-archaeology")
    parser.add_argument("db", help="postgres URL or path to a SQLite file")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("tables", help="list tables and views")

    describe = commands.add_parser("describe", help="show columns and keys")
    describe.add_argument("table")

    sample = commands.add_parser("sample", help="show a few rows")
    sample.add_argument("table")
    sample.add_argument("-n", "--limit", type=int, default=5)

    select = commands.add_parser("select", help="run a SELECT query")
    select.add_argument("query")
    select.add_argument("-n", "--limit", type=int, default=MAX_ROWS)

    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    # windows consoles can't always print what's in the data
    sys.stdout.reconfigure(errors="replace")
    try:
        db = connect(args.db)
        if args.command == "tables":
            print_rows(["name", "type"], [(t["name"], t["type"]) for t in db.list_tables()])
        elif args.command == "describe":
            print_table(db.describe_table(args.table))
        elif args.command == "sample":
            print_result(db.sample_rows(args.table, args.limit))
        else:
            print_result(db.run_select(args.query, args.limit))
        db.close()
    except (QueryError, FileNotFoundError, psycopg.OperationalError) as e:
        sys.exit(f"error: {e}")
