"""The MCP server, driven through the SDK's own client in the same process."""

import asyncio
import json

import pytest

pytest.importorskip("mcp")

from mcp import Client

from schema_archaeology.mcp_server import make_server
from schema_archaeology.tools import TOOLS
from schema_archaeology.tools_v2 import TOOLS_V2


def talk(db, *calls, v2=False):
    """Connect a client, make the calls in order, return (text, failed) for each."""

    async def session():
        async with Client(make_server(db, v2)) as client:
            results = [await client.call_tool(name, args) for name, args in calls]
            return [(r.content[0].text, r.is_error) for r in results]

    return asyncio.run(session())


@pytest.mark.parametrize("v2, expected", [(False, TOOLS), (True, TOOLS_V2)])
def test_lists_the_agents_tools_with_the_same_schemas(shop, v2, expected):
    async def session():
        async with Client(make_server(shop, v2)) as client:
            return (await client.list_tools()).tools

    tools = {t.name: t for t in asyncio.run(session())}
    agent = {t["name"]: t for t in expected}
    assert set(tools) == set(agent) - {"finish"} | {"get_report"}
    for name in set(tools) - {"get_report"}:
        assert tools[name].input_schema == agent[name]["input_schema"]
        assert tools[name].description == agent[name]["description"]


def test_read_tools(shop):
    listed, rows, bad = talk(
        shop,
        ("list_tables", {}),
        ("run_select", {"query": "SELECT count(*) AS n FROM orders"}),
        ("run_select", {"query": "SELECT nope FROM orders"}),
    )
    assert "orders" in [t["name"] for t in json.loads(listed[0])]
    assert json.loads(rows[0])["rows"] == [[40]] and not rows[1]
    assert bad == ("error: no such column: nope", True)


def test_writing_is_refused(shop):
    result, count = talk(
        shop,
        ("run_select", {"query": "DELETE FROM orders"}),
        ("run_select", {"query": "SELECT count(*) FROM orders"}),
    )
    assert result[1] and result[0].startswith("error:")
    assert json.loads(count[0])["rows"] == [[40]]


def test_the_verifier_checks_claims_and_the_report_has_what_passed(shop):
    good, wrong, issue, empty, report = talk(
        shop,
        ("record_relationship",
         {"from_column": "orders.customer_id", "to_column": "customer.id"}),
        ("record_relationship",
         {"from_column": "orders.broken_id", "to_column": "customer.id"}),
        ("record_issue", {"table": "orders", "kind": "bad_value", "description": "negative total",
                          "evidence_query": "SELECT id FROM orders WHERE total < 0"}),
        ("record_issue", {"table": "orders", "kind": "bad_value", "description": "huge total",
                          "evidence_query": "SELECT id FROM orders WHERE total > 99999"}),
        ("get_report", {}),
    )
    assert good[0].startswith("accepted") and not good[1]
    assert wrong[0].startswith("rejected: 16 of 40") and wrong[1]
    assert issue == ("accepted, 1 rows.", False)
    assert empty[0].startswith("rejected") and empty[1]

    text, failed = report
    assert not failed
    assert "| `orders.customer_id` | `customer.id` | 1 |" in text
    assert "SELECT id FROM orders WHERE total < 0" in text
    accepted, rejected = text.split("## Claims the verifier rejected")
    assert "broken_id` | `customer.id" not in accepted
    assert "orders.broken_id -> customer.id" in rejected and "huge total" in rejected


def test_mistakes_come_back_as_text(shop):
    unknown, finish, missing = talk(
        shop, ("drop_table", {}), ("finish", {"summary": "x"}), ("sample_rows", {}))
    assert unknown == ("error: no such tool: drop_table", True)
    assert finish == ("error: no such tool: finish", True)
    assert missing[1] and missing[0].startswith("error: bad arguments for sample_rows")


def test_version_2_can_take_a_claim_back(shop):
    claim = ("record_relationship", {"from_column": "orders.customer_id", "to_column": "customer.id"})
    back = ("retract_claim", {"id": "r1", "reason": "a mistake"})
    accepted, retracted, report = talk(shop, claim, back, ("get_report", {}), v2=True)
    assert accepted[0].startswith("accepted as r1 (") and not retracted[1]
    assert "## Claims the agent took back" in report[0]
    assert talk(shop, claim, back)[1] == ("error: no such tool: retract_claim", True)
