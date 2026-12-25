import json

import pytest

from schema_archaeology import misses
from schema_archaeology.agent import Limits, Trace, run_agent
from schema_archaeology.llm import FakeLLM
from schema_archaeology.score import score
from schema_archaeology.tools_v2 import ToolboxV2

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

    def run(calls, relationships=(), issues=(), traps=(), steps=60, system="agent", verify=True,
            conditional=()):
        truth = {"relationships": list(relationships), "issues": list(issues), "allowed": [],
                 "traps": list(traps), "conditional": list(conditional)}
        folder = tmp_path / "shop" / f"{system}@fake" / "run1"
        script = [calls, [("finish", {"summary": ""})]]
        report = run_agent(shop, FakeLLM(script), Limits(steps=steps),
                           Trace(folder / "trace.jsonl"), verify=verify,
                           toolbox=ToolboxV2(shop) if system == "agent_v2" else None).report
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
    ("table read, not reported", NEGATIVE, [LOOK]),
    ("table read, not reported", CUSTOMER, [("run_select", {"query": "SELECT 1 FROM ORDERS"})]),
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
    assert [m["cause"] for m in missed] == ["table read, not reported"]


def test_a_claim_that_found_another_problem_is_not_a_failed_try(explain):
    # the claim is right about the negative total and shares that row with the other problem
    cheap = {**NEGATIVE, "id": "cheap", "query": "SELECT id FROM orders WHERE total < 100"}
    missed, _, _ = explain([LOOK, report_issue("SELECT id FROM orders WHERE total < 0")],
                           issues=[NEGATIVE, cheap])
    assert [m["cause"] for m in missed] == ["table read, not reported"]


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


def take_back(id_):
    return "retract_claim", {"id": id_, "reason": "a mistake"}


def test_a_claim_that_was_taken_back(explain):
    right, wrong = relate("customer.ref", "customer.id"), relate("customer.ref", "orders.id")
    negative = report_issue("SELECT id FROM orders WHERE total < 0")
    # a right one: that's why it is missed
    missed, _, _ = explain([right, negative, right, take_back("r1"), take_back("i1")], [REF],
                           [NEGATIVE], system="agent_v2")
    assert [(m["cause"], m["detail"]) for m in missed] == [
        ("took it back", "a mistake")] * 2
    # a wrong one: it's neither a false claim nor the reason for the miss
    missed, false, _ = explain([("sample_rows", {"table": "customer"}), wrong, take_back("r1")],
                               [REF], system="agent_v2")
    assert [(m["cause"], m["detail"]) for m in missed] == [("table read, not reported", "")]
    # made again with a condition, it's the second one that is false
    _, false, _ = explain([wrong, take_back("r1"), relate_when("customer.ref", "orders.id", "id > 1")],
                          [REF], system="agent_v2")
    assert [(f["what"], f["cause"], f["line"]) for f in false] == [
        ("customer.ref -> orders.id when id > 1", "coincidence", 5)]


def relate_when(from_, to, when):
    name, args = relate(from_, to)
    return name, {**args, "when": when}


def test_claims_with_a_condition(explain):
    conditional = [{**BROKEN, "when": "id > 16"}]
    _, false, refused = explain(
        [relate_when("orders.broken_id", "customer.id", "id > 17"),   # true, counts neither way
         relate_when("orders.broken_id", "customer.id", "id > 14"),   # about the same rows, 2 orphans
         relate_when("orders.broken_id", "customer.id", "id < 10"),   # the rows that point nowhere
         relate_when("orders.broken_id", "customer.id", "id > 39")],  # a single row
        [], [NEGATIVE], [{"id": "broken", "from": "orders.broken_id"}], system="agent_v2",
        conditional=conditional)
    assert [(f["what"], f["cause"]) for f in false] == [
        ("orders.broken_id -> customer.id when id > 39", "trap")]
    assert [r["cause"] for r in refused] == ["wrong", "right"]


def test_was_the_verifier_right(explain):
    _, _, refused = explain(
        [relate("orders.broken_id", "customer.id"), relate("orders.id", "customer.id"),
         relate("orders.empty_id", "customer.id"), report_issue("SELECT nope")],
        [BROKEN, EMPTY], [NEGATIVE])
    assert [r["cause"] for r in refused] == ["wrong", "right", "empty column", "right"]


@pytest.mark.parametrize("when", ["orders_id = 1", "broken_id IS NOT NULL", "id < 0", "1 = 1"])
def test_no_to_a_broken_condition_is_right(explain, when):
    # the pair is in the answer key, but the verifier only spoke about the condition
    from_ = "orders.customer_id" if when == "1 = 1" else "orders.broken_id"
    _, _, refused = explain([relate_when(from_, "customer.id", when)], [BROKEN, CUSTOMER],
                            [NEGATIVE], system="agent_v2")
    assert [r["cause"] for r in refused] == ["right"], refused[0]["detail"]


def test_a_right_claim_about_too_few_rows(explain):
    missed, _, _ = explain([relate_when("customer.ref", "customer.id", "id = 1")], [REF],
                           system="agent_v2")
    assert [(m["cause"], m["detail"]) for m in missed] == [
        ("wrong rows", "claimed only when id = 1")]


def test_taking_back_the_right_claim_comes_before_the_wrong_one_that_replaced_it(explain):
    missed, false, _ = explain(
        [relate("customer.ref", "customer.id"), take_back("r1"), relate("customer.ref", "orders.id")],
        [REF], system="agent_v2")
    assert [m["cause"] for m in missed] == ["took it back"]
    assert [f["cause"] for f in false] == ["coincidence"]


@pytest.fixture
def page(shop, monkeypatch):
    """What write() makes of the runs explain() left behind, all of them on the shop."""
    def write(**truth):
        monkeypatch.setattr(misses, "DATASETS", {"shop": "shop"})
        monkeypatch.setattr(misses, "FIELD", {})
        monkeypatch.setattr(misses, "connect", lambda _: shop)
        monkeypatch.setattr(misses, "load_truth", lambda _: truth)
        return misses.write()
    return write


def test_the_page(explain, page, tmp_path):
    truth = {"relationships": [CUSTOMER, REF], "issues": [NEGATIVE]}
    wrong, right = relate("customer.ref", "orders.id"), relate("orders.customer_id", "customer.id")
    negative = report_issue("SELECT id FROM orders WHERE total < 0")
    explain([LOOK, wrong], **truth)
    explain([right], system="agent_unverified", **truth)
    explain([negative, right], system="hybrid", **truth)
    explain([right, take_back("r1"), negative], system="agent_v2", **truth)
    explain([], system="names_only", **truth)
    text = page(**truth)
    assert (tmp_path / "MISSES.md").read_text("utf-8") == text

    # the first lines are counted from the same rows as the tables
    first = text.split("\n\n")[1].splitlines()
    assert first[0].startswith("- In 1 run the agent missed 1 data problem and 2 relationships. "
                               "The most common cause, for 2, is *table read, not reported*: ")
    assert first[1].startswith("- With Fake (1 of 1) its false claims are most often *coincidence*")
    assert first[2] == (
        '- Of the things in the last table, 2 were missed in every run of the agent, with the '
        'verifier or without it, like "customer.ref -> customer.id" (shop, 2 runs). `hybrid`, which '
        "starts from the profiler's list, found 1 of those at least once.")
    assert first[3] == ("- `agent_v2` can take a claim back. In 1 run it missed 2 things, 1 of them "
                        "because it took back a claim that was right.")

    # a cause that never came up has no column, and names_only has no row
    table = text.split("## What was missed")[1].split("## What was claimed")[0]
    assert "| Total | took it back | wrong parent | never looked | table read, not reported |" in table
    assert "| agent | fake | 1 | 1 | 3 | 0 | 1 | 0 | 2 |" in table
    assert "| agent_v2 | fake | 1 | 1 | 2 | 1 | 0 | 1 | 0 |" in table
    assert "| names_only |" not in table and "so 3\nof its 3 misses" in table

    # what hybrid and version 2 did is apart from what the agent did by itself
    assert "| Database | What | agent | hybrid | agent_v2 | Usual cause, with an example |" in text
    assert "| shop | A negative total | Fake 2 of 2 | Fake 0 of 1 | Fake 0 of 1 | " in text
    assert "[agent run 1, step 1](shop/agent@fake/run1/trace.jsonl#L3)" in text


def test_the_page_says_how_often_the_verifier_was_wrong(explain, page):
    truth = {"relationships": [CUSTOMER, BROKEN], "issues": [NEGATIVE]}
    explain([relate("orders.broken_id", "customer.id"), relate("orders.id", "customer.id")], **truth)
    assert ("- The verifier turned down 2 claims by the agent, 0 of them on the field databases. "
            "1 of the 2 was true.") in page(**truth)


def test_a_true_claim_whose_query_was_too_slow_counts_as_wrongly_turned_down(explain, page, shop):
    truth = {"relationships": [CUSTOMER], "issues": [NEGATIVE]}
    slow = ("SELECT id FROM orders WHERE total < 0 AND 5000 = (WITH RECURSIVE n(i) AS "
            "(SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 5000) SELECT count(*) FROM n)")
    shop.timeout = 0  # no computer is fast enough for that
    _, _, refused = explain([report_issue(slow)], **truth)
    assert "took longer than 0s" in refused[0]["detail"]
    assert "1 of the 1 was true." in page(**truth)


def test_a_page_about_version_2_only(explain, page):
    explain([], [CUSTOMER], system="agent_v2")
    text = page(relationships=[CUSTOMER], issues=[])
    assert text.split("\n\n")[1].startswith("- `agent_v2` can take a claim back. In 1 run it missed "
                                            "1 thing, 0 of them")
