import json
from datetime import date
from decimal import Decimal

from schema_archaeology.tools import MAX_CELL, TOOLS, Toolbox, cell


def test_every_tool_has_a_handler_and_a_closed_schema(shop):
    box = Toolbox(shop)
    for tool in TOOLS:
        assert hasattr(box, f"_{tool['name']}")
        assert tool["input_schema"]["additionalProperties"] is False
        assert set(tool["input_schema"]["required"]) <= set(tool["input_schema"]["properties"])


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
    assert "NOT EXISTS" in box.report["queries"][0]["sql"]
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
