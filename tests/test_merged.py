"""The hard database, its answer key and its traps have to agree with each other."""

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from schema_archaeology.agent import Limits, Trace, run_agent
from schema_archaeology.baselines import single_shot_prompt
from schema_archaeology.evaluate import run_system
from schema_archaeology.llm import FakeLLM
from schema_archaeology.score import load_truth, overlap, score
from schema_archaeology.tools import MAX_CELL, MAX_MODEL_ROWS, Toolbox
from schema_archaeology.verify import check_relationship

TRUTH = load_truth("merged")
ROW_TRAPS = [t for t in TRUTH["traps"] if "query" in t]

# Columns that identify the same kind of thing. Both companies numbered them
# from 1, so a reference to one of them often fits the others too.
SAME_KIND = [
    {"EMPMAS.EMP", "EMPMAS.BDGNO", "HR_PERS.PERS_ID"},
    {"CUSMAS.CUS", "AR_CUST.CUST_ID"},
    {"VNDMAS.VND", "AP_VEND.VEND_ID"},
    {"ITMMAS.ITM", "IM_ITEM.ITEM_ID"},
    {"WHSMAS.WHS", "IM_SITE.SITE_ID"},
    {"ORDHED.ORD", "SO_HDR.SO_ID", "PO_HDR.PO_ID"},
    {"SHPHED.SHP", "SO_SHIP.SHIP_ID"},
    {"INVHED.INV", "AR_INV.INV_ID"},
]


def rows(db, query):
    return {tuple(r) for r in db.run_select(query, 100_000, 100_000)["rows"]}


def same_rows(a, b):
    """The scorer's test for "these two are about the same rows"."""
    width = min(len(next(iter(a))), len(next(iter(b))))
    return overlap(a, {row[:width] for row in b}) >= 0.5


def test_build_is_reproducible(merged_path, tmp_path):
    import make_merged

    again = make_merged.main(tmp_path / "again.sqlite")
    digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()  # noqa: E731
    assert digest(again) == digest(merged_path)


def test_the_database_is_frozen(merged_path):
    """Changing the exam after a model has taken it would spoil the comparison.
    If this fails, every result on merged has to be run again."""
    conn = sqlite3.connect(merged_path)
    content = "\n".join(conn.iterdump())
    conn.close()
    assert hashlib.sha256(content.encode()).hexdigest().startswith("67a68253b4dc9a7f")


def test_size_and_no_declared_foreign_keys(merged):
    tables = merged.list_tables()
    assert len(tables) == 44
    assert all(merged.describe_table(t["name"])["foreign_keys"] == [] for t in tables)
    assert (len(TRUTH["relationships"]), len(TRUTH["issues"]), len(TRUTH["traps"])) == (69, 30, 18)


@pytest.mark.parametrize("rel", TRUTH["relationships"], ids=lambda r: r["from"])
def test_relationship_holds(merged, rel):
    assert check_relationship(merged, rel["from"], rel["to"]).ok


@pytest.mark.parametrize("rel", TRUTH["relationships"], ids=lambda r: r["from"])
def test_the_data_settles_which_table_it_is(merged, rel):
    """If a column also fits the other company's table (or the other key of the
    same table), the answer key has to prove its choice from the rows. The only
    exception is a column with exactly the name of the key it refers to."""
    if "proof" in rel:
        right, wrong = merged.run_select(rel["proof"])["rows"][0]
        assert right >= 0.95 and wrong <= 0.5
        assert check_relationship(merged, rel["from"], rel["rival"]).ok, "not a real rival"
        return
    others = next((kind - {rel["to"]} for kind in SAME_KIND if rel["to"] in kind), set())
    fits = [o for o in others if o != rel["from"] and check_relationship(merged, rel["from"], o).ok]
    assert not fits or rel["from"].split(".")[1] == rel["to"].split(".")[1]


@pytest.mark.parametrize("item", TRUTH["issues"] + TRUTH["allowed"] + ROW_TRAPS,
                         ids=lambda i: i.get("id") or i["description"][:40])
def test_rows_are_there(merged, item):
    assert len(rows(merged, item["query"])) == item["rows"]


def test_the_scorer_can_tell_everything_apart(merged):
    """No issue is mistaken for another one, and no trap or allowed finding
    covers the same rows as an issue."""
    found = [(i.get("id", i["description"]), i["table"], rows(merged, i["query"]), kind)
             for kind in ("issues", "allowed", "traps") for i in TRUTH[kind] if "query" in i]
    for n, (a, table_a, rows_a, kind_a) in enumerate(found):
        for b, table_b, rows_b, kind_b in found[n + 1:]:
            if table_a != table_b or kind_a == kind_b == "allowed":
                continue
            assert not same_rows(rows_a, rows_b), (a, b)
            if kind_a == kind_b == "issues":
                assert not rows_a & rows_b, (a, b)


def test_every_explanation_is_in_the_database_and_readable(merged):
    """The model sees long values cut off. What explains a trap must fit."""
    for query in ("SELECT NOTE FROM MIG_NOTE", "SELECT CDSC FROM SYSCOD",
                  "SELECT MEANING FROM SY_CODE"):
        assert all(len(text) <= MAX_CELL for (text,) in rows(merged, query))


def test_most_columns_fit_many_keys(merged):
    """The README's number: 46 of the 69 fit 15 or more primary keys perfectly."""
    keys = []
    for table in merged.list_tables():
        info = merged.describe_table(table["name"])
        if len(info["primary_key"]) == 1:
            keys.append(f"{table['name']}.{info['primary_key'][0]}")
    crowded = 0
    for rel in TRUTH["relationships"]:
        checks = [check_relationship(merged, rel["from"], key) for key in keys
                  if key != rel["from"]]
        crowded += sum(c.ok and c.stats["orphans"] == 0 for c in checks) >= 15
    assert crowded == 46


@pytest.mark.parametrize("item", TRUTH["conditional"], ids=lambda c: f"{c['from']}-{c['to']}")
def test_a_condition_makes_the_reference_true(merged, item):
    """With it the claim passes, and the rows prove that it's this table. The
    same column without a condition is a trap."""
    assert check_relationship(merged, item["from"], item["to"], item["when"]).ok
    assert check_relationship(merged, item["from"], item["rival"], item["when"]).ok
    right, wrong = merged.run_select(item["proof"])["rows"][0]
    assert right >= 0.95 and wrong <= 0.05
    assert item["from"] in [t["from"] for t in TRUTH["traps"] if "from" in t and "to" not in t]


def test_conditional_claims_count_neither_way(merged):
    calls = [("record_relationship", {"from_column": c["from"], "to_column": c["to"],
                                      "when": c["when"]}) for c in TRUTH["conditional"]]
    report = run_system("agent_v2", merged, FakeLLM([claims_for_everything() + calls]),
                        Trace(), Limits())
    result = score(report, TRUTH, merged)
    assert (result["f1"], result["false"], result["trapped"]) == (1, 0, [])
    assert len(result["relationships"]["conditional"]) == len(TRUTH["conditional"]) == 5


def test_code_columns_are_not_references(merged):
    """OSTS, STATUS and so on match a code table only together with the kind of
    code, so leaving them out of the answer key is fair. The verifier agrees."""
    for column, codes in [("ORDHED.OSTS", "SYSCOD.CCOD"), ("ITMMAS.IUOM", "SYSCOD.CCOD"),
                          ("AR_INV.STATUS", "SY_CODE.VAL"), ("GL_ACCT.KIND", "SY_CODE.VAL")]:
        assert "isn't unique" in check_relationship(merged, column, codes).reason


def claims_for_everything():
    calls = [("record_relationship", {"from_column": r["from"], "to_column": r["to"]})
             for r in TRUTH["relationships"]]
    return calls + [("record_issue", {k: i[k] for k in ("table", "kind", "description")}
                     | {"evidence_query": i["query"]}) for i in TRUTH["issues"]]


def test_perfect_run_scores_one(merged):
    """Every claim and finish in a single step, the most a model could do at once."""
    turn = claims_for_everything() + [("finish", {"summary": "two merged distributors"})]
    run = run_agent(merged, FakeLLM([turn]))
    assert run.stopped == "finish" and run.report["rejected"] == []
    result = score(run.report, TRUTH, merged)
    assert result["f1"] == 1
    assert (result["correct"], result["false"], result["missed"]) == (99, 0, 0)
    assert (result["traps"], result["trapped"]) == (18, [])


# Correct claims written differently from the answer key: one row per pair, a
# different test, or the evidence from another table.
OTHER_WAYS = [
    ("duplicate-customers", "CUSMAS", """
        SELECT max(CUS) FROM CUSMAS WHERE PARCUS IS NULL
        AND CUS NOT IN (SELECT PARCUS FROM CUSMAS WHERE PARCUS IS NOT NULL)
        GROUP BY replace(CTAX, '-', '') HAVING count(*) > 1"""),
    ("cancelled-but-shipped", "ORDHED", "SELECT ORD FROM ORDHED WHERE OSTS = 'X' AND OTOT > 0"),
    ("overlapping-prices", "PRCLST", """
        SELECT a.PRCID FROM PRCLST a JOIN PRCLST b
        ON a.PITM = b.PITM AND b.PFRDT > a.PFRDT AND b.PFRDT <= a.PTODT"""),
    ("commission-not-100", "COMSPL",
     "SELECT SORD, min(SREP) FROM COMSPL GROUP BY SORD HAVING sum(SPCT) <> 100"),
    ("supervisor-circle", "EMPMAS", """
        WITH RECURSIVE top(e) AS (SELECT EMP FROM EMPMAS WHERE SPVR IS NULL
        UNION SELECT EMP FROM EMPMAS JOIN top ON SPVR = e)
        SELECT EMP FROM EMPMAS WHERE EMP NOT IN (SELECT e FROM top)"""),
    ("duplicate-items", "IM_ITEM", """
        SELECT ITEM_ID FROM IM_ITEM WHERE replace(DESCR, ' ', '') IN
        (SELECT replace(DESCR, ' ', '') FROM IM_ITEM GROUP BY 1 HAVING count(*) > 1)"""),
    ("customer-xref-mismatch", "XREF_CUST", """
        SELECT XID FROM XREF_CUST JOIN CUSMAS ON CUS = KEY_1 JOIN AR_CUST ON CUST_ID = KEY_2
        WHERE CUST_NAME NOT LIKE upper(CNAM) || '%'"""),
    ("transfer-never-arrived", "IM_TXN", """
        SELECT min(TXN_ID) FROM IM_TXN WHERE REF_TYPE = 'TR' GROUP BY REF_ID HAVING count(*) = 1"""),
]


@pytest.mark.parametrize("issue, table, query", OTHER_WAYS, ids=lambda v: v if "-" in v else "")
def test_other_ways_to_write_a_claim_count_too(merged, issue, table, query):
    box = Toolbox(merged)
    box.call("record_issue", {"table": table, "kind": "other", "description": "",
                              "evidence_query": query})
    assert score(box.report, TRUTH, merged)["issues"]["found"] == [issue]


def test_allowed_findings_count_neither_way(merged):
    turn = claims_for_everything() + [
        ("record_issue", {"table": a["table"], "kind": "other", "description": a["description"],
                          "evidence_query": a["query"]}) for a in TRUTH["allowed"]]
    result = score(run_agent(merged, FakeLLM([turn])).report, TRUTH, merged)
    assert result["f1"] == 1
    assert len(result["issues"]["allowed"]) == len(TRUTH["allowed"])


def test_every_trap_catches_a_careless_reader(merged):
    """All 18 claims get past the verifier, and all 18 are false."""
    calls = []
    for trap in TRUTH["traps"]:
        if "query" in trap:
            calls.append(("record_issue", {"table": trap["table"], "kind": "other",
                                           "description": trap["description"],
                                           "evidence_query": trap["query"]}))
        else:
            # a trap without a to is a column that refers to no one table
            calls.append(("record_relationship", {
                "from_column": trap["from"], "to_column": trap.get("to", "ORDHED.ORD")}))
    run = run_agent(merged, FakeLLM([calls]))
    assert run.report["rejected"] == []
    result = score(run.report, TRUTH, merged)
    assert result["trapped"] == sorted(t["id"] for t in TRUTH["traps"])
    assert (result["correct"], result["false"]) == (0, 18)


def test_tool_output_stays_small_enough(merged):
    box = Toolbox(merged)
    text, _ = box.call("list_tables", {})
    assert len(json.loads(text)) == 44 and len(text) < 3_000
    widest = max(len(box.call("describe_table", {"table": t["name"]})[0])
                 for t in merged.list_tables())
    assert widest < 2_000
    text, _ = box.call("run_select", {"query": "SELECT * FROM ITMMOV", "limit": 50_000})
    assert len(json.loads(text)["rows"]) == MAX_MODEL_ROWS and len(text) < 10_000
    # roughly 10,000 tokens for the one-call baseline
    assert len(single_shot_prompt(merged)) < 40_000
