"""Score an agent's report against the ground truth.

A report looks like this:

    {
      "queries": [{"id": "q1", "sql": "SELECT ..."}],
      "relationships": [
        {"from": "album.artist_id", "to": "artist.artist_id", "evidence": ["q1"]}
      ],
      "issues": [
        {"table": "album", "description": "...", "evidence": "q2"}
      ]
    }

queries is every query the agent ran. The query behind an issue has to return
the primary key of the bad rows in its first columns. Nothing in the report is
taken on trust, the issue queries are run again here.
"""

import argparse
import json
import tomllib
from pathlib import Path

from .db import PostgresDB, QueryError, connect

GROUND_TRUTH = Path(__file__).resolve().parent.parent / "ground_truth"

ALL_ROWS = 1_000_000

# An issue counts as found if the rows overlap at least this much. Reporting one
# row of each duplicated pair is half the rows and should still count.
MIN_OVERLAP = 0.5


def load_truth(name):
    """chinook_seeded has chinook's relationships and both files' issues."""
    base = name.removesuffix("_seeded")
    truth = tomllib.loads((GROUND_TRUTH / f"{base}.toml").read_text("utf-8"))
    if name != base:
        seeded = tomllib.loads((GROUND_TRUTH / f"{name}.toml").read_text("utf-8"))
        truth["issues"] = truth["issues"] + seeded["issues"]
    return truth


def norm(name):
    # the two databases spell things differently, AlbumId and album_id
    return name.lower().replace("_", "").replace('"', "").removeprefix("public.")


def ratio(part, whole):
    return part / whole if whole else None


def overlap(claimed, expected):
    width = len(next(iter(expected)))
    claimed = {tuple(row[:width]) for row in claimed}
    return len(claimed & expected) / len(claimed | expected)


def score_relationships(report, truth):
    queries = {q["id"]: norm(q["sql"]) for q in report["queries"]}
    expected = {(norm(r["from"]), norm(r["to"])): r for r in truth["relationships"]}

    def supported(claim):
        tables = [norm(claim[end].split(".")[0]) for end in ("from", "to")]
        return any(
            all(table in queries.get(id_, "") for table in tables)
            for id_ in claim.get("evidence", [])
        )

    found, wrong, unsupported = [], [], []
    seen = set()
    for claim in report["relationships"]:
        key = (norm(claim["from"]), norm(claim["to"]))
        if key in seen:
            continue
        seen.add(key)
        label = f"{claim['from']} -> {claim['to']}"
        if not supported(claim):
            unsupported.append(label)
        elif key in expected:
            found.append(key)
        else:
            wrong.append(label)

    # a column that's null everywhere can't be confirmed, so missing it is fine
    required = [key for key, r in expected.items() if not r.get("no_data")]
    missed = [key for key in required if key not in found]
    return {
        "precision": ratio(len(found), len(seen)),
        "recall": ratio(len(required) - len(missed), len(required)),
        "found": [f"{expected[k]['from']} -> {expected[k]['to']}" for k in found],
        "missed": [f"{expected[k]['from']} -> {expected[k]['to']}" for k in missed],
        "wrong": wrong,
        "unsupported": unsupported,
    }


def score_issues(report, truth, db):
    backend = "postgres" if isinstance(db, PostgresDB) else "sqlite"
    queries = {q["id"]: q["sql"] for q in report["queries"]}
    expected = {
        issue["id"]: (norm(issue["table"]), set(all_rows(db, issue["query"])))
        for issue in truth["issues"]
        if issue.get("only_in", "postgres") == backend
    }

    found, failed, unmatched = set(), [], []
    for claim in report["issues"]:
        label = f"{claim['table']}: {claim.get('description', '')}"
        sql = queries.get(claim.get("evidence"))
        if sql is None:
            failed.append(f"{label} (no query)")
            continue
        try:
            rows = all_rows(db, sql)
        except QueryError as e:
            failed.append(f"{label} ({str(e).splitlines()[0]})")
            continue
        if not rows:
            failed.append(f"{label} (query returns nothing)")
            continue
        matches = [
            id_
            for id_, (table, bad_rows) in expected.items()
            if table == norm(claim["table"]) and overlap(rows, bad_rows) >= MIN_OVERLAP
        ]
        if matches:
            found.update(matches)
        else:
            unmatched.append(label)

    return {
        "recall": ratio(len(found), len(expected)),
        "found": sorted(found),
        "missed": sorted(set(expected) - found),
        # failed claims have nothing behind them. unmatched ones do return rows,
        # so they might be real problems that aren't in the ground truth.
        "failed": failed,
        "unmatched": unmatched,
    }


def all_rows(db, query):
    return db.run_select(query, limit=ALL_ROWS, cap=ALL_ROWS)["rows"]


def score(report, truth, db):
    relationships = score_relationships(report, truth)
    issues = score_issues(report, truth, db)
    confirmed = len(relationships["found"]) + len(issues["found"])
    return {
        "relationships": relationships,
        "issues": issues,
        "hallucinated": len(relationships["wrong"])
        + len(relationships["unsupported"])
        + len(issues["failed"]),
        "queries": len(report["queries"]),
        "queries_per_fact": ratio(len(report["queries"]), confirmed),
    }


def show(value):
    return "n/a" if value is None else f"{value:.2f}"


def print_score(result):
    rel, issues = result["relationships"], result["issues"]
    print(f"relationship precision  {show(rel['precision'])}")
    print(f"relationship recall     {show(rel['recall'])}")
    print(f"issue recall            {show(issues['recall'])}")
    print(f"hallucinated claims     {result['hallucinated']}")
    print(f"queries per fact        {show(result['queries_per_fact'])}")
    details = [
        ("missed relationships", rel["missed"]),
        ("wrong relationships", rel["wrong"]),
        ("relationships without evidence", rel["unsupported"]),
        ("missed issues", issues["missed"]),
        ("issues that don't hold up", issues["failed"]),
        ("issues not in the ground truth", issues["unmatched"]),
    ]
    for title, items in details:
        if items:
            print(f"\n{title}:")
            for item in items:
                print(f"  {item}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m schema_archaeology.score")
    parser.add_argument("report", help="JSON report written by the agent")
    parser.add_argument("db", help="the database the agent explored")
    parser.add_argument("truth", help="ground truth name, like chinook_seeded")
    args = parser.parse_args(argv)

    report = json.loads(Path(args.report).read_text("utf-8"))
    db = connect(args.db)
    print_score(score(report, load_truth(args.truth), db))
    db.close()


if __name__ == "__main__":
    main()
