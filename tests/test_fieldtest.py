"""The field test: loading the real databases and sorting claims about them."""

import json
import sqlite3

import pytest

from schema_archaeology import fieldtest
from schema_archaeology.db import connect
from schema_archaeology.fieldtest import FIELD, compare
from schema_archaeology.llm import FakeLLM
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


def fake_model(script):
    """Stands in for ClaudeLLM: plays the same script in every run."""

    class Fake(FakeLLM):
        def __init__(self, model, effort):
            super().__init__(script)

    return Fake


@pytest.fixture
def small_field(tmp_path, monkeypatch, heldout_path):
    """The field test pointed at the held-out database, which needs no download."""
    monkeypatch.setattr(fieldtest, "FIELD", {"heldout": heldout_path})
    monkeypatch.setattr(fieldtest, "RESULTS", tmp_path)
    return tmp_path


def test_an_agent_run_is_scored_and_saved(small_field, monkeypatch):
    monkeypatch.setattr(fieldtest, "ClaudeLLM", fake_model([
        [("record_relationship", {"from_column": "ORDHDR.CUSTNO", "to_column": "CUSTMAST.CUSTNO"})],
        [("finish", {"summary": "orders"})],
    ]))
    fieldtest.run(["heldout"], ["agent"], ["some-model"], 2, 1.0)
    folder = small_field / "field" / "heldout" / "agent@some-model"
    assert sorted(p.name for p in folder.iterdir()) == ["run1", "run2"]
    assert (folder / "run1" / "trace.jsonl").exists()
    score = json.loads((folder / "run1" / "score.json").read_text("utf-8"))
    assert score["found"] == ["ORDHDR.CUSTNO -> CUSTMAST.CUSTNO"]
    rows = fieldtest.summary()
    assert "| heldout | agent@some-model | 2 | 1 of 20 | 0 | 0 | 0 |" in fieldtest.table(rows)
    # what the demo site reads
    assert rows[1] == {"dataset": "heldout", "system": "agent", "model": "some-model", "run": 2,
                       "documented": 20, "found": 1, "wrongly_rejected": 0, "to_check": 0,
                       "issues_to_check": 0}


def test_a_persons_answers_are_counted_next_to_the_run_they_are_about(tmp_path, monkeypatch):
    monkeypatch.setattr(fieldtest, "RESULTS", tmp_path)
    issues = [{"evidence": q, "table": "t", "description": "d", "rows": 1}
              for q in ("q1", "q2", "q3")]
    report = {"relationships": [], "rejected": [], "issues": issues}
    for n in (1, 2):
        folder = tmp_path / "field" / "airports" / "agent@some-model" / f"run{n}"
        folder.mkdir(parents=True)
        (folder / "report.json").write_text(json.dumps(report), "utf-8")
        score = compare(report, {"relationships": []})
        (folder / "score.json").write_text(json.dumps(score), "utf-8")
    before = fieldtest.summary()
    assert "person" not in fieldtest.table(before)

    # word for word what the review page copies
    review = tmp_path / "field" / "airports" / "review.json"
    review.write_text('{"run":"agent@some-model/run2","date":"2026-12-26",'
                      '"answers":{"q1":"wrong","q2":"mixed"},"notes":{"q2":"one is fine"},'
                      '"first":{"q2":"wrong"}}', "utf-8")
    rows = fieldtest.summary()
    assert rows[0] == before[0]
    assert rows[1] == {**before[1], "checked_by_person": {
        "date": "2026-12-26", "wrong": 1, "not_wrong": 0, "mixed": 1, "unclear": 0,
        "changed_after_ai": 1}}
    assert ("airports, agent@some-model, run 2: checked by a person on 2026-12-26: 1 really "
            "wrong, 0 not wrong, 1 some of each, 0 can't tell, of 3 issues. 1 of the answers "
            "were changed") in fieldtest.table(rows)

    review.write_text('{"run":"agent@some-model/run2","date":"2026-12-26",'
                      '"answers":{"q9":"wrong"}}', "utf-8")
    with pytest.raises(ValueError, match="doesn't fit"):
        fieldtest.summary()


def test_a_run_cut_off_by_the_budget_is_not_a_result(small_field, monkeypatch, capsys):
    monkeypatch.setattr(fieldtest, "ClaudeLLM", fake_model([[("list_tables", {})]] * 3))
    monkeypatch.setattr("schema_archaeology.agent.cost", lambda model, usage: 1.0)
    fieldtest.run(["heldout"], ["agent"], ["some-model"], 2, 1.0)
    out = capsys.readouterr().out
    assert "run1 stopped on usd, not saved" in out
    assert "skipping heldout agent@some-model run2" in out
    assert not list(small_field.glob("field/*/*/*/score.json"))


@pytest.mark.parametrize("usd, steps, stopped", [(5.0, 60, "usd"), (0.0, 1, "steps")])
def test_a_run_that_reaches_its_own_limit_is_a_result(small_field, monkeypatch, usd, steps,
                                                      stopped):
    # the same rule as in evaluate.py
    monkeypatch.setattr(fieldtest, "ClaudeLLM", fake_model([[("list_tables", {})]] * 3))
    monkeypatch.setattr("schema_archaeology.agent.cost", lambda model, usage: usd)
    fieldtest.run(["heldout"], ["agent"], ["some-model"], 1, 20.0, steps)
    folder = small_field / "field" / "heldout" / "agent@some-model" / "run1"
    assert json.loads((folder / "report.json").read_text("utf-8"))["run"]["stopped"] == stopped
    assert (folder / "score.json").exists()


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
