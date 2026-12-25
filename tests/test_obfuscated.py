"""The obfuscated copies: same data, no names. Skipped if they aren't built."""

import psycopg
import pytest

from schema_archaeology.db import connect
from schema_archaeology.score import load_truth, score
from schema_archaeology.verify import check_relationship

from conftest import PG_SERVER

NAMES = ["chinook_obf", "sakila_obf"]


@pytest.fixture(scope="module", params=NAMES)
def obf(request):
    try:
        db = connect(f"postgresql://reader:reader@{PG_SERVER}/{request.param}")
    except psycopg.OperationalError:
        pytest.skip(f"{request.param} isn't built")
    yield request.param, db, load_truth(request.param)
    db.close()


def test_no_original_name_survives(obf):
    name, db, truth = obf
    tables = truth["names"]["tables"]
    columns = {c.split(".")[1] for c in truth["names"]["columns"]}
    listed = [t["name"] for t in db.list_tables()]
    assert sorted(listed) == sorted(tables.values())
    # nothing anywhere in the catalog still spells out an old name
    leftovers = db.run_select(
        """
        SELECT relname::text FROM pg_class WHERE relnamespace = 'public'::regnamespace
        UNION SELECT attname::text FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
              WHERE c.relnamespace = 'public'::regnamespace AND a.attnum > 0
        UNION SELECT proname::text FROM pg_proc WHERE pronamespace = 'public'::regnamespace
        UNION SELECT typname::text FROM pg_type WHERE typnamespace = 'public'::regnamespace
        """,
        10_000, 10_000,
    )["rows"]
    assert len(leftovers) > len(tables)
    for (leftover,) in leftovers:
        assert leftover not in tables, leftover
        assert leftover not in columns, leftover


def test_no_two_tables_share_a_column_name(obf):
    _, _, truth = obf
    new_columns = [c.split(".")[1] for c in truth["names"]["columns"].values()]
    assert len(new_columns) == len(set(new_columns))


def test_relationships_still_hold_under_the_new_names(obf):
    _, db, truth = obf
    for rel in truth["relationships"]:
        verdict = check_relationship(db, rel["from"], rel["to"])
        assert verdict.ok or rel.get("no_data"), (rel, verdict.reason)


def test_same_issues_as_the_seeded_database(obf):
    name, db, truth = obf
    source = load_truth(truth["source"])
    assert [i["id"] for i in truth["issues"]] == [
        i["id"] for i in source["issues"] if "only_in" not in i]
    for issue, original in zip(truth["issues"], [i for i in source["issues"] if "only_in" not in i]):
        assert len(issue["keys"]) == original["rows"]


def test_answer_key_scores_one(obf):
    """A report built from the answer key itself gets full marks."""
    name, db, truth = obf
    report = {"queries": [], "relationships": [], "issues": []}

    def query(sql):
        report["queries"].append({"id": f"q{len(report['queries'])}", "sql": sql})
        return report["queries"][-1]["id"]

    for rel in truth["relationships"]:
        tables = rel["from"].split(".")[0], rel["to"].split(".")[0]
        report["relationships"].append(
            {"from": rel["from"], "to": rel["to"],
             "evidence": [query(f"SELECT 1 FROM {tables[0]}, {tables[1]}")]})
    for issue in truth["issues"]:
        pk = db.describe_table(issue["table"])["primary_key"]
        rows = ", ".join("(" + ", ".join(str(v) for v in k) + ")" for k in issue["keys"])
        sql = f"SELECT {', '.join(pk)} FROM {issue['table']} WHERE ({', '.join(pk)}) IN ({rows})"
        # the comment keeps two problems on the same rows two different queries
        report["issues"].append({"table": issue["table"],
                                 "evidence": query(f"{sql} -- {issue['id']}")})
    result = score(report, truth, db)
    assert result["f1"] == 1 and result["false"] == 0
