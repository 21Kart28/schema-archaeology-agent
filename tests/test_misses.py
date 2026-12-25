import json

import pytest

from schema_archaeology import misses
from schema_archaeology.agent import Limits, Trace, run_agent
from schema_archaeology.llm import FakeLLM
from schema_archaeology.score import score

NEGATIVE = {"id": "negative", "kind": "bad_value", "table": "orders", "only_in": "sqlite",
            "description": "A negative total", "query": "SELECT id FROM orders WHERE total < 0"}
CUSTOMER = {"from": "orders.customer_id", "to": "customer.id"}
BROKEN = {"from": "orders.broken_id", "to": "customer.id"}
REF = {"from": "customer.ref", "to": "customer.id"}
EMPTY = {"from": "orders.empty_id", "to": "customer.id", "no_data": True}
LOOK = ("sample_rows", {"table": "orders"})


def relate(from_, to):
    return "record_relationship", {"from_column": from_, "to_column": to}


def report_issue(query, kind="bad_value"):
    return "record_issue", {"table": "orders", "kind": kind, "description": "bad total",
                            "evidence_query": query}


@pytest.fixture
def explain(shop, tmp_path, monkeypatch):
    """Run a scripted model on the shop, save the run, and explain what it got wrong."""
    monkeypatch.setattr(misses, "RESULTS", tmp_path)

    def run(calls, relationships=(), issues=(), traps=(), steps=60, system="agent", verify=True):
        truth = {"relationships": list(relationships), "issues": list(issues), "allowed": [],
                 "traps": list(traps)}
        folder = tmp_path / "shop" / f"{system}@fake" / "run1"
        script = [calls, [("finish", {"summary": ""})]]
        report = run_agent(shop, FakeLLM(script), Limits(steps=steps),
                           Trace(folder / "trace.jsonl"), verify=verify).report
        result = score(report, truth, shop)
        (folder / "report.json").write_text(json.dumps(report, default=str))
        (folder / "score.json").write_text(json.dumps(result))
        missed, false, refused = misses.read_run(folder, misses.settle(truth, shop), shop)
        # whatever the cause, every miss and every false claim is listed exactly once
        assert len(missed) == result["missed"]
        assert len(false) == result["false"]
        return missed, false, refused
    return run


@pytest.mark.parametrize("cause, item, calls", [
    ("turned down", BROKEN, [LOOK, relate("orders.broken_id", "customer.id")]),
    ("turned down", NEGATIVE, [LOOK, report_issue("SELECT id FROM orders WHERE totl < 0")]),
    ("wrong rows", NEGATIVE, [LOOK, report_issue("SELECT id FROM orders WHERE total < 100")]),
    ("wrong parent", REF, [relate("customer.ref", "orders.id")]),
    ("never looked", NEGATIVE, [("sample_rows", {"table": "customer"})]),
    ("looked and didn't say", NEGATIVE, [LOOK]),
    ("looked and didn't say", CUSTOMER, [("run_select", {"query": "SELECT 1 FROM ORDERS"})]),
])
def test_every_cause_of_a_miss(explain, cause, item, calls):
    kind = "relationships" if "from" in item else "issues"
    missed, _, _ = explain(calls, **{kind: [item]})
    assert [m["cause"] for m in missed] == [cause]


def test_ran_out(explain):
    missed, _, _ = explain([LOOK], issues=[NEGATIVE], steps=1)
    assert (missed[0]["cause"], missed[0]["detail"]) == ("ran out", "stopped on steps")


def test_a_refused_claim_that_was_put_right_is_not_the_cause(explain):
    small = {**NEGATIVE, "id": "small", "query": "SELECT id FROM orders WHERE total = 10"}
    missed, _, _ = explain([report_issue("SELECT id FROM orders WHERE totl < 0"),
                            report_issue("SELECT id FROM orders WHERE total < 0"), LOOK],
                           issues=[NEGATIVE, small])
    assert [m["cause"] for m in missed] == ["looked and didn't say"]


def test_a_claim_that_found_another_problem_is_not_a_failed_try(explain):
    # the claim is right about the negative total and shares that row with the other problem
    cheap = {**NEGATIVE, "id": "cheap", "query": "SELECT id FROM orders WHERE total < 100"}
    missed, _, _ = explain([LOOK, report_issue("SELECT id FROM orders WHERE total < 0")],
                           issues=[NEGATIVE, cheap])
    assert [m["cause"] for m in missed] == ["looked and didn't say"]


@pytest.mark.parametrize("cause, call, verify", [
    ("trap", report_issue("SELECT id FROM orders WHERE total = 50"), True),
    ("trap", relate("line.pos", "customer.id"), True),
    ("doesn't hold", relate("orders.broken_id", "customer.id"), False),
    ("doesn't hold", report_issue("SELECT nope"), False),
    ("coincidence", relate("customer.ref", "orders.id"), True),
    ("not in the answer key", relate("line.qty", "customer.id"), True),
    ("not in the answer key", report_issue("SELECT id FROM orders WHERE id = 3"), True),
])
def test_every_cause_of_a_false_claim(explain, cause, call, verify):
    traps = [{"id": "fifty", "table": "orders", "only_in": "sqlite",
              "query": "SELECT id FROM orders WHERE total = 50"},
             {"id": "positions", "from": "line.pos"}]
    _, false, _ = explain([call], [REF], [NEGATIVE], traps, verify=verify)
    assert [f["cause"] for f in false] == [cause]


def test_was_the_verifier_right(explain):
    _, _, refused = explain(
        [relate("orders.broken_id", "customer.id"), relate("orders.id", "customer.id"),
         relate("orders.empty_id", "customer.id"), report_issue("SELECT nope")],
        [BROKEN, EMPTY], [NEGATIVE])
    assert [r["cause"] for r in refused] == ["wrong", "right", "empty column", "right"]


def test_the_page(explain, shop, monkeypatch, tmp_path):
    explain([LOOK], [CUSTOMER], [NEGATIVE])
    explain([], [CUSTOMER], [NEGATIVE], system="agent_unverified")
    monkeypatch.setattr(misses, "DATASETS", {"shop": "shop"})
    monkeypatch.setattr(misses, "FIELD", {})
    monkeypatch.setattr(misses, "connect", lambda _: shop)
    monkeypatch.setattr(misses, "load_truth", lambda _: {
        "relationships": [CUSTOMER], "issues": [NEGATIVE]})
    text = misses.write()
    assert (tmp_path / "MISSES.md").read_text("utf-8") == text
    assert "| agent | fake | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 2 |" in text
    assert "| agent_unverified | fake | 1 | 1 | 2 | 0 | 0 | 0 | 2 | 0 | 0 |" in text
    # missed by both systems, so it's in the list, with a link to the line in the trace
    assert "| 2 | shop | A negative total | fake 2 of 2 | " in text
    assert "[agent run 1, step 1](shop/agent@fake/run1/trace.jsonl#L3)" in text
