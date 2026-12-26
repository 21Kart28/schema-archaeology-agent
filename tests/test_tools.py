import json
from datetime import date
from decimal import Decimal

import pytest

from schema_archaeology.agent import SYSTEM, SYSTEM_UNVERIFIED
from schema_archaeology.tools import MAX_CELL, TOOLS, UNVERIFIED_TOOLS, Toolbox, cell


def test_every_tool_has_a_handler_and_a_closed_schema(shop):
    box = Toolbox(shop)
    for tool in TOOLS:
        assert hasattr(box, f"_{tool['name']}")
        assert tool["input_schema"]["additionalProperties"] is False
        assert set(tool["input_schema"]["required"]) <= set(tool["input_schema"]["properties"])


def test_only_the_listed_tools_can_be_called(shop):
    box = Toolbox(shop)
    # _rows and _unchecked are methods of the toolbox. They aren't tools
    empty = {"columns": [], "rows": [], "truncated": False}
    assert box.call("rows", {"result": empty}) == ("error: no such tool: rows", True)
    assert box.call("unchecked", {"claim": {}, "verdict": None})[1]
    assert box.report["relationships"] == []


def test_read_tools_return_json(shop):
    box = Toolbox(shop)
    text, failed = box.call("list_tables", {})
    assert not failed
    assert {"name": "orders", "type": "table"} in json.loads(text)
    text, _ = box.call("describe_table", {"table": "line"})
    assert json.loads(text)["primary_key"] == ["order_id", "pos"]
    text, _ = box.call("sample_rows", {"table": "customer", "limit": 2})
    assert json.loads(text)["rows"] == [[1, "Ana", "Lima", 1], [2, "Bo", "Lima", 1]]


def test_run_select_is_cut_to_20_rows_and_logged(shop):
    box = Toolbox(shop)
    text, _ = box.call("run_select", {"query": "SELECT id FROM orders"})
    result = json.loads(text)
    assert len(result["rows"]) == 20 and result["truncated"]
    assert box.report["queries"] == [{"id": "q1", "sql": "SELECT id FROM orders"}]
    text, _ = box.call("run_select", {"query": "SELECT id FROM orders", "limit": 5000})
    assert len(json.loads(text)["rows"]) == 40  # capped at 100, there are only 40


def test_errors_come_back_as_text_instead_of_raising(shop):
    box = Toolbox(shop)
    assert box.call("run_select", {"query": "SELECT nope FROM orders"}) == (
        "error: no such column: nope", True)
    assert box.call("run_select", {"query": "DROP TABLE orders"})[1]
    assert box.call("describe_table", {"table": "nope"}) == ("error: no such table: nope", True)
    assert box.call("drop_database", {}) == ("error: no such tool: drop_database", True)
    assert "bad arguments" in box.call("run_select", {})[0]
    assert "bad arguments" in box.call("sample_rows", {"table": "orders", "rows": 3})[0]
    # the model can't reach methods that aren't tools
    assert box.call("rows", {"result": {}})[1]
    assert box.call("log_query", {"sql": "x"})[1]
    # a failed query isn't logged, so nothing can cite it as evidence
    assert box.report["queries"] == []


def test_accepted_relationship_is_stored_with_real_names_and_evidence(shop):
    box = Toolbox(shop)
    text, failed = box.call("record_relationship", {
        "from_column": "ORDERS.Customer_ID", "to_column": "customer.id", "note": "who ordered"})
    assert (text, failed) == ("accepted. 1 rows point at a missing parent.", False)
    rel = box.report["relationships"][0]
    assert (rel["from"], rel["to"], rel["note"]) == ("orders.customer_id", "customer.id",
                                                     "who ordered")
    # the evidence is the verifier's own query, not anything the model ran
    assert box.report["queries"][0]["id"] == rel["evidence"][0]
    assert "LEFT JOIN" in box.report["queries"][0]["sql"]
    assert box.call("record_relationship", {
        "from_column": "orders.customer_id", "to_column": "customer.id"})[0] == "already recorded"
    assert len(box.report["relationships"]) == 1


def test_rejected_claims_are_kept_apart(shop):
    box = Toolbox(shop)
    text, failed = box.call("record_relationship", {
        "from_column": "orders.broken_id", "to_column": "customer.id"})
    assert failed and text.startswith("rejected: 16 of 40")
    text, failed = box.call("record_issue", {
        "table": "orders", "kind": "bad_value", "description": "huge totals",
        "evidence_query": "SELECT id FROM orders WHERE total > 9999"})
    assert (text, failed) == ("rejected: the query returns no rows", True)
    assert box.report["relationships"] == [] and box.report["issues"] == []
    assert [c["type"] for c in box.report["rejected"]] == ["relationship", "issue"]


def test_accepted_issue(shop):
    box = Toolbox(shop)
    text, failed = box.call("record_issue", {
        "table": "orders", "kind": "bad_value", "description": "negative total",
        "evidence_query": "SELECT id FROM orders WHERE total < 0"})
    assert (text, failed) == ("accepted, 1 rows.", False)
    issue = box.report["issues"][0]
    assert issue["rows"] == 1 and issue["kind"] == "bad_value"
    assert box.report["queries"] == [
        {"id": issue["evidence"], "sql": "SELECT id FROM orders WHERE total < 0"}]


def test_without_the_verifier_every_claim_is_recorded(shop):
    box = Toolbox(shop, verify=False)
    wrong = {"from_column": "orders.broken_id", "to_column": "customer.id"}
    empty = {"table": "orders", "kind": "bad_value", "description": "huge totals",
             "evidence_query": "SELECT id FROM orders WHERE total > 9999"}
    broken = {**empty, "evidence_query": "SELECT nope FROM orders"}
    # the model gets the same answer whether a claim is right or wrong
    for name, args in [("record_relationship", wrong), ("record_issue", empty),
                       ("record_issue", broken),
                       ("record_relationship", {**wrong, "from_column": "orders.customer_id"})]:
        assert box.call(name, args) == ("recorded, not checked.", False)
    assert box.report["rejected"] == []
    # what the verifier would have said is kept for the results
    assert "16 of 40" in box.report["relationships"][0]["would_reject"]
    assert "would_reject" not in box.report["relationships"][1]
    assert [i["would_reject"] for i in box.report["issues"]] == [
        "the query returns no rows", "the query failed: no such column: nope"]
    # a column that doesn't exist can't be written down as a claim at all
    assert box.call("record_relationship", {**wrong, "to_column": "customer.nope"})[1]


def test_the_unverified_agent_is_not_promised_a_check():
    assert [t["name"] for t in UNVERIFIED_TOOLS] == [t["name"] for t in TOOLS]
    assert [t["input_schema"] for t in UNVERIFIED_TOOLS] == [t["input_schema"] for t in TOOLS]
    told = SYSTEM_UNVERIFIED + " ".join(t["description"] for t in UNVERIFIED_TOOLS)
    assert "ejected" not in told and "harness" not in told
    assert "harness re-checks each one" in SYSTEM and "harness" in TOOLS[4]["description"]


def test_finish(shop):
    box = Toolbox(shop)
    assert not box.finished
    box.call("finish", {"summary": "a shop"})
    assert box.finished and box.report["summary"] == "a shop"


def test_cell():
    assert cell(None) is None
    assert cell(Decimal("3")) == 3 and cell(Decimal("3.50")) == 3.5
    assert cell(date(2024, 5, 1)) == "2024-05-01"
    assert cell(b"\x00\x01\x02") == "<3 bytes>"
    long = cell("x" * 500)
    assert len(long) == MAX_CELL and long.endswith("...")


@pytest.mark.parametrize("name, args", [
    ("describe_table", {"table": "?"}),
    ("sample_rows", {"table": "?"}),
    ("sample_rows", {"table": "artist", "limit": "?"}),
    ("run_select", {"query": "?"}),
    ("record_relationship", {"from_column": "?", "to_column": "artist.id"}),
    ("record_relationship", {"from_column": "album.artist_id", "to_column": "?"}),
    ("record_issue", {"table": "?", "kind": "other", "description": "", "evidence_query": "SELECT 1"}),
    ("record_issue", {"table": "artist", "kind": "other", "description": "", "evidence_query": "?"}),
])
def test_wrong_types_never_raise(db, name, args):
    for bad in [None, 7, ["orders"], {"a": 1}, "\ud800", "\x00", ""]:
        text, failed = Toolbox(db).call(name, {k: bad if v == "?" else v for k, v in args.items()})
        # the only call here that makes sense is limit=7
        assert text and (failed or bad == 7 and "limit" in args)


def test_infinity_in_a_result_does_not_raise(pg):
    assert Toolbox(pg).call("run_select", {"query": "SELECT 'Infinity'::numeric"})[1]
