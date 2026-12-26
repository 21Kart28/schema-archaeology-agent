import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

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
    if table.get("not_readable"):
        print(f"\nnot readable by this role: {', '.join(table['not_readable'])}")
    if table["primary_key"]:
        print(f"\nprimary key: {', '.join(table['primary_key'])}")
    if table["foreign_keys"]:
        print("\nforeign keys:")
    for fk in table["foreign_keys"]:
        cols, ref_cols = ", ".join(fk["columns"]), ", ".join(fk["ref_columns"])
        ref_table = fk["ref_table"] or "a table this role can't read"
        print(f"  {cols} -> {ref_table} ({ref_cols})")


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

    profile = commands.add_parser(
        "profile", help="find relationships and issues by measuring the data (no LLM)")
    profile.add_argument("-o", "--out", help="folder for report.json and report.md")

    explore = commands.add_parser(
        "explore", help="let the agent explore the database (uses the Claude API)")
    explore.add_argument("-o", "--out", default="run", help="folder for the report and trace")
    explore.add_argument("--model", default=None)
    explore.add_argument("--effort", default="medium")
    explore.add_argument("--steps", type=int, default=60, help="most model calls allowed")
    explore.add_argument("--max-usd", type=float, default=2.0, help="stop at this cost")
    explore.add_argument("--hybrid", action="store_true",
                         help="give the agent the profiler's findings to start from")
    again = explore.add_mutually_exclusive_group()
    again.add_argument("--resume", action="store_true",
                       help="go on with the run in the folder, from its last whole step. "
                            "Limits count for the whole run")
    again.add_argument("--force", action="store_true",
                       help="write over the run that is already in the folder")
    # one or the other, because the two were never measured together
    changed = explore.add_mutually_exclusive_group()
    changed.add_argument("--v2", action="store_true",
                         help="use version 2 of the agent, which can take claims back")
    changed.add_argument("--notes", action="store_true",
                         help="tell the agent to read tables of notes and codes first")

    checks = commands.add_parser(
        "checks", help="turn a report's findings into SQL checks that can be run again")
    checks.add_argument("report", help="report.json from profile or explore")
    checks.add_argument("-o", "--out", default="checks", help="folder for the .sql files")

    check = commands.add_parser(
        "check", help="run the checks. Exits 1 on new bad rows, 2 if a check can't run")
    check.add_argument("folder")

    mcp = commands.add_parser(
        "mcp", help="serve the tools to an MCP client such as Claude Code (stdio)")
    mcp.add_argument("--v2", action="store_true", help="the tools of agent_v2, see tools_v2.py")

    return parser.parse_args(argv)


def save(folder, report, db):
    from .report import render

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(report, indent=1, default=str), "utf-8")
    (folder / "report.md").write_text(render(report, db), "utf-8")
    print(f"\nwrote {folder / 'report.md'} and {folder / 'report.json'}")


def print_findings(report):
    from .verify import label

    print(f"{len(report['relationships'])} relationships")
    for rel in report["relationships"]:
        print(f"  {label(rel)}")
    print(f"\n{len(report['issues'])} issues")
    for issue in report["issues"]:
        print(f"  {issue['table']}: {issue['description']} ({issue['rows']} rows)")
    if report["rejected"]:
        print(f"\n{len(report['rejected'])} claims rejected by the verifier")
    if report.get("retracted"):
        print(f"\n{len(report['retracted'])} claims taken back")


def run_profile(db, args):
    from .profiler import run_profiler

    if args.out:
        # now, so a folder that can't be written is an error before the work and not after
        Path(args.out).mkdir(parents=True, exist_ok=True)
    report = run_profiler(db)
    print_findings(report)
    if args.out:
        save(args.out, report, db)


def run_explore(db, args):
    # imported here so the other commands work without the anthropic package
    from .agent import SYSTEM_NOTES, SYSTEM_V2, CantResume, Limits, Trace, run_agent
    from .llm import DEFAULT_MODEL, ClaudeLLM
    from .profiler import hints, profile
    from .tools import Toolbox
    from .tools_v2 import TOOLS_V2, ToolboxV2

    out = Path(args.out)
    state = out / "state.json"
    if args.resume and not state.exists():
        sys.exit(f"error: {out} holds no run that could go on (no state.json)")
    # A run that got through one step has left its state, and one that ended has left its
    # report. A first call that failed (no key) leaves only a trace, and that may go.
    if not args.resume and (state.exists() or (out / "report.json").exists()):
        if not args.force:
            # opening the trace empties it, and the run in there may have cost money
            sys.exit(f"error: {out} already holds a run. Go on with it (--resume), choose "
                     "another folder (-o) or write over it (--force)")
        for name in ("state.json", "report.json", "report.md"):
            (out / name).unlink(missing_ok=True)
    try:
        llm = ClaudeLLM(args.model or DEFAULT_MODEL, args.effort)
    except ModuleNotFoundError as e:
        # a missing package of ours should still look like the bug it is
        if (e.name or "").split(".")[0] != "anthropic":
            raise
        sys.exit('error: the agent needs an extra: pip install -e ".[agent]"')
    except ValueError as e:  # a model without a price
        sys.exit(f"error: {e}")
    trace = Trace(out / "trace.jsonl", append=args.resume)
    # a resumed run has the profiler's list in its first message already
    start = hints(profile(db)) if args.hybrid and not args.resume else None
    # made here and not in run_agent, so that Ctrl-C still leaves us the claims
    box = ToolboxV2(db) if args.v2 else Toolbox(db)
    changed = {}
    if args.v2:
        changed = dict(tools=TOOLS_V2, system=SYSTEM_V2)
    elif args.notes:
        changed = dict(system=SYSTEM_NOTES)
    go_on = "To go on from the last whole step, run the same command again with --resume"
    try:
        run = run_agent(db, llm, Limits(steps=args.steps, usd=args.max_usd), trace, hints=start,
                        toolbox=box, state=state, **changed)
    except CantResume as e:
        sys.exit(f"error: {e}")
    except KeyboardInterrupt:
        trace.close()
        print("\ninterrupted. What was recorded until now:")
        print_findings(box.report)
        if state.exists():  # or not even the first step was done, and there is nothing to keep
            save(out, box.report, db)
            print(f"{go_on}.")
        sys.exit(130)
    # after an error the last event is the end of the run, the one before it says why
    error = trace.events[-2]["error"] if run.stopped == "error" else None
    if error and run.steps == 0:
        # most likely the key, so there's nothing to report and one thing to say
        sys.exit(f"error: the first call to the model failed. Is ANTHROPIC_API_KEY set?\n{error}")
    print_findings(run.report)
    print(f"\nstopped on: {run.stopped}. {run.steps} steps, about ${run.usd:.2f}")
    if error:
        print(error)
    save(out, run.report, db)
    if state.exists():
        # a limit counts for the whole run, so the same limit would stop it again at once
        higher = {"usd": " and a higher --max-usd", "steps": " and a higher --steps"}
        print(f"{go_on}{higher.get(run.stopped, '')}.")


def run_checks(db, args):
    from .checks import write_checks

    try:
        report = json.loads(Path(args.report).read_text("utf-8"))
        if not {"queries", "relationships", "issues"} <= set(report):
            raise ValueError
    except (ValueError, TypeError):  # not JSON, or not a report
        sys.exit(f"error: {args.report} isn't a report.json from profile or explore")
    print(f"wrote {write_checks(db, report, args.out)} checks to {args.out}")


def run_check(db, args):
    from .checks import run_checks

    try:
        code = run_checks(db, args.folder)
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        # exit code 1 is for new bad rows, and this never got to look
        print(f"error: {Path(args.folder) / 'checks.json'} isn't what `checks` wrote ({e!r})",
              file=sys.stderr)
        sys.exit(2)
    sys.exit(code)


def run_mcp(db, args):
    try:
        from .mcp_server import run
    except ModuleNotFoundError as e:
        # a missing package of ours should still look like the bug it is
        if (e.name or "").split(".")[0] != "mcp":
            raise
        sys.exit('error: the MCP server needs an extra: pip install -e ".[mcp]"')
    run(db, args.v2)


def main(argv=None):
    args = parse_args(argv)
    # windows consoles can't always print what's in the data
    sys.stdout.reconfigure(errors="replace")
    try:
        db = connect(args.db)
        # these two let a model write the queries, and send it what they return
        warning = db.role_warning() if args.command in ("explore", "mcp") else None
        if warning:
            print(f"warning: {warning}. docs/least-privilege.md has a role that can read "
                  "your tables and nothing else", file=sys.stderr)
        if args.command == "tables":
            print_rows(["name", "type"], [(t["name"], t["type"]) for t in db.list_tables()])
        elif args.command == "describe":
            print_table(db.describe_table(args.table))
        elif args.command == "sample":
            print_result(db.sample_rows(args.table, args.limit))
        elif args.command == "profile":
            run_profile(db, args)
        elif args.command == "explore":
            run_explore(db, args)
        elif args.command == "checks":
            run_checks(db, args)
        elif args.command == "check":
            run_check(db, args)
        elif args.command == "mcp":
            run_mcp(db, args)
        else:
            print_result(db.run_select(args.query, args.limit))
        db.close()
    except BrokenPipeError:
        # the reader went away (| head). Without this Python complains again on its way out
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(1)
    # OSError: no such file, no right to write, a file where a folder should be
    except (QueryError, OSError, psycopg.OperationalError, sqlite3.DatabaseError) as e:
        if args.command == "check":
            # exit code 1 would say there are new bad rows, and it never got to look
            print(f"error: {e}", file=sys.stderr)
            sys.exit(2)
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
