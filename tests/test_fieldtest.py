"""The field test: loading the real databases and sorting claims about them."""

import sqlite3

import pytest

from schema_archaeology.db import connect
from schema_archaeology.fieldtest import FIELD, compare
from schema_archaeology.score import load_truth
from schema_archaeology.verify import check_relationship

TRUTH = {
    "relationships": [{"from": "flight.plane", "to": "plane.id"},
                      {"from": "flight.origin", "to": "airport.code"},
                      {"from": "flight.dest", "to": "airport.code"}],
    "allowed_relationships": [{"from": "weather.origin", "to": "airport.code"}],
}


def report(relationships=(), rejected=(), issues=()):
    return {
        "relationships": [{"from": a, "to": b} for a, b in relationships],
        "rejected": [{"type": "relationship", "from": a, "to": b, "reason": ""}
                     for a, b in rejected],
        "issues": list(issues),
    }


def test_claims_are_sorted_into_found_missed_and_to_check():
    result = compare(report([("flight.origin", "airport.code"), ("flight.day", "plane.id"),
                             ("weather.origin", "airport.code")]), TRUTH)
    assert result["found"] == ["flight.origin -> airport.code"]
    assert result["missed"] == ["flight.plane -> plane.id", "flight.dest -> airport.code"]
    # the allowed one isn't in here, and nothing is called false
    assert result["to_check"] == ["flight.day -> plane.id"]


def test_a_documented_reference_our_verifier_refused_is_reported():
    result = compare(report(rejected=[("Flight.Plane", "plane.id"), ("flight.day", "plane.id")]),
                     TRUTH)
    assert result["found"] == []
    assert result["wrongly_rejected"] == ["flight.plane -> plane.id"]


def test_rejected_issues_dont_break_the_comparison():
    claims = report(issues=[{"table": "flight", "description": "late", "rows": 3}])
    claims["rejected"].append({"type": "issue", "table": "flight", "description": "x",
                               "reason": "the query returns no rows"})
    assert compare(claims, TRUTH)["issues_to_check"] == ["flight: late (3 rows)"]


def test_csv_loader_guesses_types_and_nulls(tmp_path):
    from load_field import load_csv

    conn = sqlite3.connect(tmp_path / "t.sqlite")
    load_csv(conn, "t", 'id,"code","miles","note"\n1,007,2,NA\n2,010,2.5,"a, b"\n', "id",
             empty=("", "NA"))
    types = {name: type_ for _, name, type_, *_ in conn.execute("PRAGMA table_info(t)")}
    assert types == {"id": "INTEGER", "code": "TEXT", "miles": "REAL", "note": "TEXT"}
    assert conn.execute("SELECT * FROM t").fetchall() == [
        (1, "007", 2.0, None), (2, "010", 2.5, "a, b")]
    assert [row[1] for row in conn.execute("PRAGMA table_info(t)") if row[5]] == ["id"]
    conn.close()


@pytest.mark.parametrize("name", FIELD)
def test_the_verifier_agrees_with_the_documentation(name):
    """All but one of the documented references hold up.

    The exception is a real reference with 15% orphans, over the verifier's
    limit of 5%. If that limit changes this test should change with it.
    """
    if not FIELD[name].exists():
        pytest.skip("run scripts/load_field.py first")
    db = connect(str(FIELD[name]))
    truth = load_truth(name)
    refused = [r["from"] for r in truth["relationships"] + truth.get("allowed_relationships", [])
               if not check_relationship(db, r["from"], r["to"]).ok]
    db.close()
    assert refused == (["flights.tailnum"] if name == "nycflights" else [])
