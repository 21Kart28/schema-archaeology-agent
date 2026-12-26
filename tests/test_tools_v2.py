"""Version 2 of the agent's tools: ids, taking back, conditions, rivals."""

import json
import re
import sqlite3
import time

import psycopg
import pytest

from schema_archaeology import checks, rivals
from schema_archaeology.agent import LAST_RULE, SYSTEM, SYSTEM_V2, Limits, Trace
from schema_archaeology.db import connect
from schema_archaeology.evaluate import run_system
from schema_archaeology.llm import FakeLLM
from schema_archaeology.report import render
from schema_archaeology.score import score
from schema_archaeology.tools import TOOLS
from schema_archaeology.tools_v2 import MAX_RIVALS, TOOLS_V2, ToolboxV2
from schema_archaeology.verify import check_relationship

from conftest import PG_PASSWORD, PG_SERVER

# A ticket is about a machine or about a room. machine and room are numbered
# from 1, so every machine number up to 12 is a room number too. badge.no is a
# unique column that isn't the declared key.
TICKETS = """
CREATE TABLE machine (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE room (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE badge (id INTEGER PRIMARY KEY, no INTEGER, shade TEXT);
CREATE TABLE ticket (id INTEGER PRIMARY KEY, kind TEXT, about INTEGER, price INTEGER);
"""


def fill(run):
    for i in range(1, 31):
        run(f"INSERT INTO machine VALUES ({i}, 'machine {i}')")
    for i in range(1, 13):
        run(f"INSERT INTO room VALUES ({i}, 'room {i}')")
        run(f"INSERT INTO badge VALUES ({i + 500}, {i}, 'blue')")
    for i in range(1, 61):  # 30 about machines, 24 about rooms, 6 about nothing
        kind, about = (("M", i) if i <= 30 else ("R", i % 12 + 1) if i <= 54 else ("X", "NULL"))
        run(f"INSERT INTO ticket VALUES ({i}, '{kind}', {about}, {i * 100})")


@pytest.fixture(scope="module")
def tickets_sqlite(tmp_path_factory):
    path = tmp_path_factory.mktemp("tickets") / "tickets.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript(TICKETS)
        fill(conn.execute)
    conn.close()
    return str(path)


@pytest.fixture(scope="module")
def tickets_postgres(postgres_url):
    name = postgres_url.rpartition("/")[2] + "_tickets"
    admin = f"postgresql://postgres:{PG_PASSWORD}@{PG_SERVER}"
    server = psycopg.connect(f"{admin}/postgres", autocommit=True)
    server.execute(f"CREATE DATABASE {name}")
    with psycopg.connect(f"{admin}/{name}") as conn:
        conn.execute(TICKETS)
        fill(conn.execute)
    yield f"postgresql://reader:reader@{PG_SERVER}/{name}"
    server.execute(f"DROP DATABASE {name} WITH (FORCE)")
    server.close()


@pytest.fixture(params=["tickets_sqlite", "tickets_postgres"])
def tickets(request):
    db = connect(request.getfixturevalue(request.param))
    yield db
    db.close()


def relate(box, from_, to, **more):
    return box.call("record_relationship", {"from_column": from_, "to_column": to, **more})


NEGATIVE = {"table": "orders", "kind": "bad_value", "description": "negative total",
            "evidence_query": "SELECT id FROM orders WHERE total < 0"}


# ------------------------------------------------------------------- taking back

def test_a_claim_gets_an_id_and_can_be_taken_back(shop):
    box = ToolboxV2(shop)
    assert relate(box, "orders.customer_id", "customer.id")[0].startswith(
        "accepted as r1 (orders.customer_id -> customer.id). 1 rows point at a missing parent.")
    assert box.call("record_issue", NEGATIVE) == ("accepted as i1, 1 rows.", False)
    # the answer names the claim, so a wrong id is noticed
    assert box.call("retract_claim", {"id": "r1", "reason": "wrong table"}) == (
        "took back r1 (orders.customer_id -> customer.id).", False)
    assert box.call("retract_claim", {"id": "i1", "reason": "a refund"}) == (
        "took back i1 (orders: negative total).", False)
    assert box.report["relationships"] == [] and box.report["issues"] == []
    assert [(c["type"], c["id"], c["reason"]) for c in box.report["retracted"]] == [
        ("relationship", "r1", "wrong table"), ("issue", "i1", "a refund")]


def test_a_restored_notebook_does_not_give_out_an_id_twice(shop):
    box = ToolboxV2(shop)
    relate(box, "orders.customer_id", "customer.id")
    box.call("record_issue", NEGATIVE)
    box.call("retract_claim", {"id": "r1", "reason": "wrong table"})
    # as explore --resume does it: the report went through a file, the toolbox is new
    again = ToolboxV2(shop)
    again.restore(json.loads(json.dumps(box.report)))
    assert relate(again, "orders.customer_id", "customer.id")[0].startswith("accepted as r2 (")
    assert again.call("record_issue", NEGATIVE)[0].startswith("accepted as i2,")
    assert [c["id"] for c in again.report["retracted"]] == ["r1"]


def test_two_claims_from_one_column_are_pointed_out(tickets):
    box = ToolboxV2(tickets)
    relate(box, "ticket.about", "badge.no", when="kind = 'R'")
    assert "you also have" not in relate(box, "ticket.about", "machine.id", when="kind = 'M'")[0]
    text = relate(box, "ticket.about", "machine.id")[0]
    assert "you also have r1 (ticket.about -> badge.no when kind = 'R') and r2 (" in text


def test_a_claim_can_be_made_again_and_gets_a_new_id(shop):
    box = ToolboxV2(shop)
    relate(box, "orders.customer_id", "customer.id")
    assert relate(box, "ORDERS.customer_id", "customer.id") == ("already recorded as r1", False)
    box.call("retract_claim", {"id": "r1", "reason": "not sure"})
    assert relate(box, "orders.customer_id", "customer.id")[0].startswith("accepted as r2 ")
    assert [r["id"] for r in box.report["relationships"]] == ["r2"]


def test_only_a_standing_claim_can_be_taken_back(shop):
    box = ToolboxV2(shop)
    relate(box, "orders.customer_id", "customer.id")
    box.call("retract_claim", {"id": "r1", "reason": "x"})
    for id_ in ("r1", "r2", "", None, 7):
        assert box.call("retract_claim", {"id": id_, "reason": "x"}) == (
            f"error: there is no claim {id_}", True)
    assert "bad arguments" in box.call("retract_claim", {"id": "r1"})[0]
    assert len(box.report["retracted"]) == 1


def test_rejected_claims_get_no_id(shop):
    box = ToolboxV2(shop)
    assert relate(box, "orders.broken_id", "customer.id")[0].startswith("rejected: 16 of 40")
    assert box.call("record_issue", {**NEGATIVE, "evidence_query": "SELECT 1 WHERE 1 = 2"})[1]
    assert relate(box, "orders.customer_id", "customer.id")[0].startswith("accepted as r1 ")


# -------------------------------------------------------------------- conditions

def test_only_the_rows_the_condition_picks_are_checked(tickets):
    assert not check_relationship(tickets, "ticket.about", "badge.no").ok  # 18 of 54 don't fit
    verdict = check_relationship(tickets, "ticket.about", "badge.no", "kind = 'R'")
    assert verdict.ok and verdict.stats["child_rows"] == 24 and verdict.stats["orphans"] == 0
    verdict = check_relationship(tickets, "ticket.about", "room.id", "kind = 'M'")
    assert verdict.reason == "18 of 30 values in ticket.about (60%) don't exist in room.id"


def test_one_column_can_have_several_conditions(tickets):
    box = ToolboxV2(tickets)
    assert relate(box, "ticket.about", "machine.id", when="kind = 'M'")[0].startswith(
        "accepted as r1 (ticket.about -> machine.id when kind = 'M').")
    assert relate(box, "ticket.about", "room.id", when="kind = 'R'")[0].startswith("accepted as r2 ")
    assert relate(box, "ticket.about", "room.id", when=" kind = 'R' ") == (
        "already recorded as r2", False)
    assert [(r["to"], r["when"]) for r in box.report["relationships"]] == [
        ("machine.id", "kind = 'M'"), ("room.id", "kind = 'R'")]
    # an empty condition is none
    relate(box, "ticket.about", "machine.id", when="")
    assert "when" not in box.report["relationships"][2]


@pytest.mark.parametrize("when, problem", [
    ("kind = 'Z'", "no row with a value in ticket.about meets the condition"),
    ("kind = 'X'", "no row with a value in ticket.about meets the condition"),
    ("1 = 1", "the condition is true for every row"),
    ("about IS NOT NULL", "the condition can't be about ticket.about itself"),
    ('"about" < 20 AND kind = \'M\'', "the condition can't be about ticket.about itself"),
    ("kind = E'\\'' OR kind = 'M'", "it can't hold a backslash"),
    ("query_to_xml('select 1', true, true, '') IS NOT NULL", "a function that runs a query"),
    ("nope = 1", "the condition doesn't work: "),
    ("kind = 'M", "a quote isn't closed"),
    ("kind = 'M' LIMIT 1", "the condition doesn't work: "),
    ("count(*) > 1", "the condition doesn't work: "),
    ("kind", "the condition doesn't work: "),
    ("price", "the condition doesn't work: "),
    ("kind = 'M', 1", "the condition doesn't work: "),
    # text in double quotes would be a column in postgres and text in SQLite
    ('kind = "M"', 'ticket has no column "M". Text goes in single quotes'),
    # what could make the harness count other rows than the ones it was told
    ("1 = 1) OR (kind = 'M'", "its brackets don't match"),
    ("(kind = 'M'", "its brackets don't match"),
    ("kind = 'M') --", "it can't hold a semicolon, a comment"),
    ("kind = 'M' /* or", "it can't hold a semicolon, a comment"),
    ("kind = 'M'; DROP TABLE ticket", "it can't hold a semicolon, a comment"),
    ("$$a$$ = kind", "a $$ quote"),
    ("about IN (SELECT id FROM room)", "not a subquery"),
    ("about IN (TABLE room)", "not a subquery"),
    ("about IN room", "not a subquery"),
])
def test_a_condition_that_is_not_one_comes_back_as_text(tickets, when, problem):
    box = ToolboxV2(tickets)
    text, failed = relate(box, "ticket.about", "machine.id", when=when)
    assert failed and text.startswith("rejected: ") and problem in text
    assert box.report["relationships"] == [] and box.report["rejected"][0]["when"] == when


@pytest.mark.parametrize("when", [
    "kind IN ('M', 'R;--(') AND (price < 3100 OR kind = 'it''s')",
    '"kind" = \'M\'', '"ticket"."kind" = \'M\'', "ticket.kind LIKE 'M%'",
    "CASE WHEN kind = 'M' THEN 1 = 1 ELSE 1 = 0 END", "kind\n= 'M'",
])
def test_an_ordinary_condition_is_fine(tickets, when):
    text, failed = relate(ToolboxV2(tickets), "ticket.about", "machine.id", when=when)
    assert not failed, text


@pytest.mark.parametrize("when", [None, 7, ["kind"], {"a": 1}, "\ud800", "\x00"])
def test_odd_conditions_never_raise(tickets, when):
    text, failed = relate(ToolboxV2(tickets), "ticket.about", "machine.id", when=when)
    assert text and failed == (when is not None)


# ------------------------------------------------------------------------ rivals

def test_rivals_are_named_closest_first(tickets):
    box = ToolboxV2(tickets)
    text, failed = relate(box, "ticket.about", "room.id", when="kind = 'R'")
    # badge.no and room.id have the same 12 values, then 30 machines, then 60 tickets
    assert not failed and "the same values also fit badge.no, machine.id, ticket.id. " in text
    assert "proves nothing by itself" in text and "take the claim back" in text
    assert "Not all tables" not in text
    stats = box.report["relationships"][0]["stats"]
    assert stats["rivals"] == ["badge.no", "machine.id", "ticket.id"] and stats["all_compared"]
    # badge.id starts at 501 and badge.shade repeats
    text, _ = relate(box, "badge.id", "badge.id")
    assert text == "rejected: a column can't point at itself"


def test_without_rivals_the_answer_is_short(tmp_path):
    path = tmp_path / "two.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE a (id INTEGER PRIMARY KEY); INSERT INTO a VALUES (71), (72), (73);
            CREATE TABLE b (n INTEGER, a INTEGER); INSERT INTO b VALUES (1, 71), (2, 71), (3, 72);
            CREATE VIEW v AS SELECT * FROM a; CREATE TABLE empty (id INTEGER PRIMARY KEY);""")
    conn.close()
    db = connect(str(path))
    assert relate(ToolboxV2(db), "b.a", "a.id") == ("accepted as r1 (b.a -> a.id).", False)
    db.close()


def test_five_percent_misses_still_fit_and_the_answer_stops_at_five(tmp_path):
    path = tmp_path / "many.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE child (n INTEGER)")
        conn.executemany("INSERT INTO child VALUES (?)", [(1 + i % 20,) for i in range(200)])
        # t18 lacks 2 of the 20 values (10%), t19 lacks one (5%), the others have them all
        for size in range(18, 28):
            conn.execute(f"CREATE TABLE t{size} (id INTEGER PRIMARY KEY)")
            conn.executemany(f"INSERT INTO t{size} VALUES (?)", [(i + 1,) for i in range(size)])
    conn.close()
    db = connect(str(path))
    box = ToolboxV2(db)
    text, _ = relate(box, "child.n", "t20.id")
    fits = [f"t{size}.id" for size in (19, 21, 22, 23, 24, 25, 26, 27)]
    assert box.report["relationships"][0]["stats"]["rivals"] == fits
    assert "also fit 8 other keys, among them " + ", ".join(fits[:MAX_RIVALS]) + ". " in text
    db.close()


def test_when_the_time_is_up_it_says_so_and_goes_on_with_the_next_claim(tickets, monkeypatch):
    box = ToolboxV2(tickets)
    monkeypatch.setattr(rivals, "SECONDS", 0)
    text, failed = relate(box, "ticket.about", "machine.id")
    assert not failed and text == (
        "accepted as r1 (ticket.about -> machine.id). Not all tables were compared.")
    assert box.report["relationships"][0]["stats"]["all_compared"] is False
    monkeypatch.setattr(rivals, "SECONDS", 3)
    assert "Not all" not in relate(box, "ticket.about", "room.id", when="kind = 'R'")[0]


def test_a_table_that_cannot_be_read_is_skipped(tickets, monkeypatch):
    box = ToolboxV2(tickets)
    read = box.keys.read_table

    def slow(table):
        if table == "badge":
            raise rivals.QueryError("query took longer than 5s")
        read(table)

    monkeypatch.setattr(box.keys, "read_table", slow)
    text, _ = relate(box, "ticket.about", "room.id", when="kind = 'R'")
    assert "also fit machine.id, ticket.id. " in text and text.endswith("Not all tables were compared.")


def test_columns_that_cannot_be_keys(tickets):
    assert rivals.is_unique([1, None, 2]) and not rivals.is_unique([1, 1])
    assert not rivals.is_unique([None]) and not rivals.is_unique([])
    assert not rivals.is_unique([["a", "list"], ["from", "postgres"]])


def test_rivals_are_fast_on_the_hard_database(merged):
    box = ToolboxV2(merged)
    started = time.monotonic()
    for _ in range(20):
        relate(box, "SO_HDR.CUST", "CUSMAS.CUS")
        box.report["relationships"].clear()
    assert time.monotonic() - started < 5
    text, _ = relate(box, "SO_HDR.CUST", "CUSMAS.CUS")
    assert "among them AR_CUST.CUST_ID," in text  # the right one, as it happens
    assert len(text) < 450


# --------------------------------------------------------- what the model is told

def test_version_2_is_version_1_plus_the_new_parts():
    assert SYSTEM.count(LAST_RULE) == 1 and LAST_RULE in SYSTEM_V2
    before, after = SYSTEM.split(LAST_RULE)
    assert SYSTEM_V2.startswith(before + LAST_RULE) and SYSTEM_V2.endswith(after)
    old, new = ({t["name"]: t for t in tools} for tools in (TOOLS, TOOLS_V2))
    assert set(new) - set(old) == {"retract_claim"}
    assert [name for name in old if old[name] != new[name]] == ["record_relationship"]
    assert new["record_relationship"]["description"].startswith(
        old["record_relationship"]["description"])


def test_the_new_words_name_nothing_in_the_benchmark(merged):
    told = SYSTEM_V2 + json.dumps(TOOLS_V2)
    for table in merged.list_tables():
        names = [table["name"]] + [c["name"] for c in merged.describe_table(table["name"])["columns"]]
        assert not [n for n in names if re.search(rf"\b{n}\b", told)]


def test_a_whole_run_as_agent_v2(tickets):
    llm = FakeLLM([
        [("record_relationship", {"from_column": "ticket.about", "to_column": "machine.id"})],
        [("retract_claim", {"id": "r1", "reason": "only when kind is M"}),
         ("record_relationship", {"from_column": "ticket.about", "to_column": "machine.id",
                                  "when": "kind = 'M'"})],
        [("finish", {"summary": "tickets"})],
    ])
    report = run_system("agent_v2", tickets, llm, Trace(), Limits())
    assert llm.requests[0]["system"] == SYSTEM_V2 and llm.requests[0]["tools"] == TOOLS_V2
    assert [r["id"] for r in report["relationships"]] == ["r2"]
    assert report["run"]["stopped"] == "finish" and len(report["retracted"]) == 1


# ------------------------------------------------------------ report.md and checks

def test_the_report_shows_the_condition(tickets):
    box = ToolboxV2(tickets)
    relate(box, "ticket.about", "machine.id", when="kind = 'M' OR kind || '' = \"kind\" AND 1 = 0")
    relate(box, "ticket.about", "room.id", when="kind\n = 'R'")
    relate(box, "ticket.about", "machine.id")
    box.call("retract_claim", {"id": "r3", "reason": "not every row"})
    text = render(box.report, tickets)
    # in quotes in the diagram, so no " of its own. In a table, so no bare |
    assert "ticket }o--|| room : \"about when kind = 'R'\"" in text
    assert "\"about when kind = 'M' OR kind || '' = 'kind' AND 1 = 0\"" in text
    machine = "`machine.id` when `kind = 'M' OR kind \\|\\| '' = \"kind\" AND 1 = 0`"
    assert f"| `ticket.about` | {machine} | 0 |  |" in text
    assert f"| `about` | integer |  | {machine}, `room.id` when `kind = 'R'` |" in text.replace(
        "INTEGER", "integer")
    assert "## Claims the agent took back\n\n- ticket.about -> machine.id. _not every row_" in text


def test_line_breaks_and_pipes_dont_break_the_report(tickets):
    box = ToolboxV2(tickets)
    relate(box, "ticket.about", "machine.id", when="kind = 'M'", note="machines |\nnot rooms")
    box.call("record_issue", {"table": "ticket", "kind": "other", "description": "two\nlines | here",
                              "evidence_query": "SELECT id FROM ticket"})
    relate(box, "ticket.id", "machine.id", when="kind\n= 'M'")
    box.call("retract_claim", {"id": "r2", "reason": "wrong,\n\nsee the notes"})
    text = render(box.report, tickets)
    assert "| 0 | machines \\| not rooms |\n" in text
    assert "`ticket`: two lines | here\n" in text  # a heading may have a |
    assert "- ticket.id -> machine.id when kind = 'M'. _wrong, see the notes_\n" in text


def test_the_check_keeps_the_condition(tickets):
    box = ToolboxV2(tickets)
    relate(box, "ticket.about", "room.id", when="kind = 'R' AND ticket.id > 0")
    check = checks.from_report(tickets, box.report)[0]
    assert check["about"].endswith("room.id when kind = 'R' AND ticket.id > 0.")
    assert checks.bad_rows(tickets, check["sql"], 1) == []
    # with the wrong rows it finds the machines that aren't room numbers
    claim = {**box.report["relationships"][0], "when": "kind = 'M'"}
    assert len(checks.bad_rows(tickets, checks.missing_parents(tickets, claim)["sql"], 1)) == 18


# ----------------------------------------------------------------------- scoring

def result(db, claims, conditional=(), traps=(), relationships=()):
    box = ToolboxV2(db)
    for to, when in claims:
        text, failed = relate(box, "ticket.about", to, when=when)
        assert not failed, text
    truth = {"relationships": list(relationships), "issues": [], "traps": list(traps),
             "conditional": [dict(zip(("from", "to", "when"), c)) for c in conditional]}
    return score(box.report, truth, db)


ROOMS = ("ticket.about", "room.id", "kind = 'R'")
MACHINES = ("ticket.about", "machine.id", "kind = 'M'")
TRAP = {"id": "about", "from": "ticket.about"}


def test_a_conditional_claim_that_matches_counts_neither_way(tickets):
    # written differently, but about 20 of the same 24 rows
    r = result(tickets, [("room.id", "kind = 'R' AND id > 34")], [ROOMS], [TRAP])
    assert (r["correct"], r["false"], r["trapped"]) == (0, 0, [])
    assert r["relationships"]["conditional"] == ["ticket.about -> room.id when kind = 'R' AND id > 34"]


@pytest.mark.parametrize("to, when", [
    ("room.id", "kind = 'R' AND id > 44"),  # 10 of 24 rows
    ("room.id", "id <= 12"),                # none of them
    ("machine.id", "kind = 'R'"),           # the wrong table
    ("machine.id", ""),                     # it doesn't say that this is only true for some
])
def test_any_other_claim_on_that_column_is_false(tickets, to, when):
    r = result(tickets, [(to, when)], [ROOMS, MACHINES], [TRAP])
    assert (r["correct"], r["false"], r["trapped"]) == (0, 1, ["about"])
    assert "conditional" not in r["relationships"]


def test_a_condition_on_a_documented_pair_counts_once(tickets):
    truth = [{"from": "ticket.about", "to": "machine.id"}]
    r = result(tickets, [("machine.id", "id > 3"), ("machine.id", "id > 4")], relationships=truth)
    assert (r["correct"], r["false"], r["missed"]) == (1, 0, 0)
    assert r["relationships"]["precision"] == 1


def test_a_condition_on_a_few_rows_is_not_the_relationship(tickets):
    """Or a claim that fails for its orphans could be made about the one row that fits."""
    truth = [{"from": "ticket.about", "to": "machine.id"}]
    r = result(tickets, [("machine.id", "id = 1")], relationships=truth)
    assert (r["correct"], r["false"], r["missed"]) == (0, 0, 1)


def test_the_scorer_does_not_trust_a_condition(tickets):
    """A report could have been written by anything, so a condition that isn't one matches nothing."""
    claim = {"from": "ticket.about", "to": "room.id", "when": "1 = 2) OR (kind = 'R'",
             "evidence": ["q1"]}
    report = {"queries": [{"id": "q1", "sql": "ticket room"}], "relationships": [claim], "issues": []}
    truth = {"relationships": [], "issues": [], "conditional": [dict(zip(("from", "to", "when"), ROOMS))]}
    assert score(report, truth, tickets)["false"] == 1
