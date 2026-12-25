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

The headline number is f1 (the README calls it Verified F1). It puts
relationships and issues in one pool:

    correct  claims that match the ground truth
    false    claims that don't: wrong or unsupported relationships, issues
             whose query fails, and issues that match nothing planted
    missed   ground truth nobody claimed

    precision = correct / (correct + false)     how much of what it said is true
    recall    = correct / (correct + missed)    how much of the truth it found
    f1        = 2 * precision * recall / (precision + recall)

Some true findings aren't planted problems (two actors who share a name). They
are listed under [[allowed]] in the ground truth and count neither way.

Some things look wrong and aren't, and the database itself says why (a negative
invoice that is a credit memo). Those can be listed under [[traps]]. Claiming
one is a false claim like any other. It's also listed under "trapped", so the
results can say how many of them a system fell for.

Version 2 of the agent can give a relationship a condition ("when"), for a
column that means different things in different rows. Such columns are listed
under [[conditional]] with the condition for each meaning. A claim that picks
at least half of the same rows counts neither way, because version 1 has no way
to make it, and the two should stay comparable.
"""

import argparse
import json
import tomllib
from pathlib import Path

from .db import PostgresDB, QueryError, connect, quote
from .verify import check_condition, key, resolve, sql_name

GROUND_TRUTH = Path(__file__).resolve().parent.parent / "ground_truth"

ALL_ROWS = 1_000_000

# An issue counts as found if the rows overlap at least this much. Reporting one
# row of each duplicated pair is half the rows and should still count.
MIN_OVERLAP = 0.5


def load_truth(name):
    """chinook_seeded has chinook's relationships and both files' issues.

    The obfuscated databases (chinook_obf) have a generated .json file instead,
    written by scripts/obfuscate.py. Their issues list the keys of the bad rows
    instead of a query, because the original queries use the original names.
    """
    generated = GROUND_TRUTH / f"{name}.json"
    if generated.exists():
        return json.loads(generated.read_text("utf-8"))
    base = name.removesuffix("_seeded")
    truth = tomllib.loads((GROUND_TRUTH / f"{base}.toml").read_text("utf-8"))
    if name != base:
        seeded = tomllib.loads((GROUND_TRUTH / f"{name}.toml").read_text("utf-8"))
        truth["issues"] = truth["issues"] + seeded["issues"]
    truth.setdefault("allowed", [])
    # a file can say once, at the top, which engine all its queries are for
    if "only_in" in truth:
        for item in truth["issues"] + truth["allowed"] + truth.get("traps", []):
            item.setdefault("only_in", truth["only_in"])
    return truth


def norm(name):
    # the two databases spell things differently, AlbumId and album_id
    return name.lower().replace("_", "").replace('"', "").removeprefix("public.")


def ratio(part, whole):
    return part / whole if whole else None


def overlap(claimed, expected):
    """Jaccard overlap of two sets of row keys: shared rows / all rows."""
    width = len(next(iter(expected)))
    claimed = {key(row[:width]) for row in claimed}
    return len(claimed & expected) / len(claimed | expected)


def expected_rows(db, item):
    """The keys of the rows a ground truth issue is about."""
    if "keys" in item:
        return {tuple(k) for k in item["keys"]}
    return {key(row) for row in all_rows(db, item["query"])}


def label(claim):
    when = f" when {claim['when']}" if claim.get("when") else ""
    return f"{claim['from']} -> {claim['to']}{when}"


def same_condition(db, claim, item):
    """Do the two conditions pick about the same rows of the referring table?"""
    try:
        table, _ = resolve(db, claim["from"])
        check_condition(db, table, claim["when"])
        a, b = claim["when"], item["when"]
        both, either = db.run_select(
            f"SELECT count(CASE WHEN ({a}) AND ({b}) THEN 1 END), "
            f"count(CASE WHEN ({a}) OR ({b}) THEN 1 END) FROM {sql_name(db, table)}")["rows"][0]
    except QueryError:
        return False
    return either > 0 and both / either >= MIN_OVERLAP


def covers(db, claim):
    """Is the claim about most rows of its column? Without a condition it always is."""
    if not claim.get("when"):
        return True
    try:
        table, column = resolve(db, claim["from"])
        check_condition(db, table, claim["when"])
        column = quote(column)
        picked, filled = db.run_select(
            f"SELECT count(CASE WHEN {claim['when']} THEN {column} END), count({column}) "
            f"FROM {sql_name(db, table)}")["rows"][0]
    except QueryError:
        return False
    return filled > 0 and picked / filled >= MIN_OVERLAP


def score_relationships(report, truth, db):
    queries = {q["id"]: norm(q["sql"]) for q in report["queries"]}
    expected = {(norm(r["from"]), norm(r["to"])): r for r in truth["relationships"]}

    def supported(claim):
        tables = [norm(claim[end].split(".")[0]) for end in ("from", "to")]
        return any(
            all(table in queries.get(id_, "") for table in tables)
            for id_ in claim.get("evidence", [])
        )

    # a trap with no "to" is a column that doesn't refer to any one table
    traps = [(trap["id"], norm(trap["from"]), norm(trap.get("to", "")))
             for trap in truth.get("traps", []) if "from" in trap]

    def matches_conditional(claim, key):
        return any(key == (norm(item["from"]), norm(item["to"])) and same_condition(db, claim, item)
                   for item in truth.get("conditional", []))

    found, wrong, unsupported, conditional, trapped = [], [], [], [], set()
    seen = set()
    for claim in report["relationships"]:
        key = (norm(claim["from"]), norm(claim["to"]))
        when = claim.get("when", "")
        # with conditions there can be two true claims about one pair, but
        # the relationship they found is still one
        if key in found or (key, when) in seen:
            continue
        seen.add((key, when))
        if not supported(claim):
            unsupported.append(label(claim))
        elif key in expected and covers(db, claim):
            found.append(key)
        # true, but about a few rows only: not the relationship that was asked for
        elif key in expected or (when and matches_conditional(claim, key)):
            conditional.append(label(claim))
        else:
            wrong.append(label(claim))
            trapped |= {id_ for id_, from_, to in traps
                        if from_ == key[0] and to in ("", key[1])}

    # a column that's null everywhere can't be confirmed, so missing it is fine
    required = [key for key, r in expected.items() if not r.get("no_data")]
    missed = [key for key in required if key not in found]
    result = {
        "precision": ratio(len(found), len(found) + len(wrong) + len(unsupported)),
        "recall": ratio(len(required) - len(missed), len(required)),
        "found": [f"{expected[k]['from']} -> {expected[k]['to']}" for k in found],
        "missed": [f"{expected[k]['from']} -> {expected[k]['to']}" for k in missed],
        "wrong": wrong,
        "unsupported": unsupported,
    }
    if conditional:
        result["conditional"] = conditional
    return result, trapped


def score_issues(report, truth, db):
    backend = "postgres" if isinstance(db, PostgresDB) else "sqlite"
    queries = {q["id"]: q["sql"] for q in report["queries"]}
    expected = {
        issue["id"]: (norm(issue["table"]), expected_rows(db, issue))
        for issue in truth["issues"]
        if issue.get("only_in", "postgres") == backend
    }
    allowed = [
        (norm(item["table"]), expected_rows(db, item))
        for item in truth.get("allowed", [])
        if item.get("only_in", "postgres") == backend
    ]
    traps = [
        (trap["id"], norm(trap["table"]), expected_rows(db, trap))
        for trap in truth.get("traps", [])
        if "query" in trap and trap.get("only_in", "postgres") == backend
    ]

    found, failed, unmatched, tolerated, trapped = set(), [], [], [], set()
    seen = set()
    for claim in report["issues"]:
        label = f"{claim['table']}: {claim.get('description', '')}"
        sql = queries.get(claim.get("evidence"))
        # the same query twice is one claim, whatever the description says
        if (norm(claim["table"]), sql) in seen:
            continue
        if sql is not None:
            seen.add((norm(claim["table"]), sql))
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
            # One claim finds one issue. Two planted problems can sit on the
            # same rows (blank district and blank phone, in every address), and
            # reporting one of them isn't finding both.
            new = [id_ for id_ in matches if id_ not in found]
            found.add((new or matches)[0])
        elif any(
            table == norm(claim["table"]) and overlap(rows, ok_rows) >= MIN_OVERLAP
            for table, ok_rows in allowed
        ):
            tolerated.append(label)
        else:
            unmatched.append(label)
            trapped |= {id_ for id_, table, rows_ in traps
                        if table == norm(claim["table"]) and overlap(rows, rows_) >= MIN_OVERLAP}

    return {
        "recall": ratio(len(found), len(expected)),
        "found": sorted(found),
        "missed": sorted(set(expected) - found),
        # failed claims have nothing behind them. unmatched ones do return rows,
        # but not rows anyone planted or allowed, so they count as false.
        "failed": failed,
        "unmatched": unmatched,
        "allowed": tolerated,
    }, trapped


def all_rows(db, query):
    return db.run_select(query, limit=ALL_ROWS, cap=ALL_ROWS)["rows"]


def score(report, truth, db):
    relationships, trapped = score_relationships(report, truth, db)
    issues, more = score_issues(report, truth, db)
    confirmed = len(relationships["found"]) + len(issues["found"])
    false = (
        len(relationships["wrong"])
        + len(relationships["unsupported"])
        + len(issues["failed"])
        + len(issues["unmatched"])
    )
    missed = len(relationships["missed"]) + len(issues["missed"])
    precision = ratio(confirmed, confirmed + false)
    recall = ratio(confirmed, confirmed + missed)
    f1 = 0.0
    if confirmed:
        f1 = 2 * precision * recall / (precision + recall)
    result = {
        "f1": f1,
        "precision": precision,
        "recall": recall,
        "correct": confirmed,
        "false": false,
        "missed": missed,
        "relationships": relationships,
        "issues": issues,
        "hallucinated": len(relationships["wrong"])
        + len(relationships["unsupported"])
        + len(issues["failed"]),
        "queries": len(report["queries"]),
        "queries_per_fact": ratio(len(report["queries"]), confirmed),
    }
    if truth.get("traps"):
        result["traps"] = len(truth["traps"])
        result["trapped"] = sorted(trapped | more)
    return result


def show(value):
    return "n/a" if value is None else f"{value:.2f}"


def print_score(result):
    rel, issues = result["relationships"], result["issues"]
    print(f"verified F1             {show(result['f1'])}")
    print(f"  precision             {show(result['precision'])}")
    print(f"  recall                {show(result['recall'])}")
    print(f"relationship precision  {show(rel['precision'])}")
    print(f"relationship recall     {show(rel['recall'])}")
    print(f"issue recall            {show(issues['recall'])}")
    print(f"hallucinated claims     {result['hallucinated']}")
    print(f"queries per fact        {show(result['queries_per_fact'])}")
    if "traps" in result:
        print(f"fell for                {len(result['trapped'])} of {result['traps']} traps")
    details = [
        ("missed relationships", rel["missed"]),
        ("wrong relationships", rel["wrong"]),
        ("relationships without evidence", rel["unsupported"]),
        ("true under their condition, not counted", rel.get("conditional", [])),
        ("missed issues", issues["missed"]),
        ("issues that don't hold up", issues["failed"]),
        ("issues not in the ground truth", issues["unmatched"]),
        ("true but not planted, not counted", issues["allowed"]),
        ("traps it fell for", result.get("trapped", [])),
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
