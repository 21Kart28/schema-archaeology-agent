import json

from schema_archaeology.baselines import (names_only_prompt, run_name_heuristic, run_one_call,
                                          single_shot_prompt)
from schema_archaeology.llm import FakeLLM
from schema_archaeology.profiler import family, hints, profile, run_profiler
from schema_archaeology.report import render
from schema_archaeology.score import load_truth, score


def pairs(report):
    return {(r["from"], r["to"]) for r in report["relationships"]}


def test_name_heuristic_only_finds_matching_names(heldout):
    found = pairs(run_name_heuristic(heldout))
    assert ("ORDHDR.CUSTNO", "CUSTMAST.CUSTNO") in found
    assert ("ORDDTL.ITEM_ID", "ITEMMAST.ITEM_ID") in found
    # nothing in the name SLSREP says it's an employee number
    assert not any(child == "CUSTMAST.SLSREP" for child, _ in found)
    result = score(run_name_heuristic(heldout), load_truth("heldout"), heldout)
    assert result["relationships"]["precision"] == 1
    assert result["issues"]["found"] == []


def test_profiler_finds_relationships_without_reading_names(heldout):
    found = profile(heldout)
    rels = {(r["from"], r["to"]) for r in found["relationships"]}
    assert ("CUSTMAST.SLSREP", "EMPL.EMPNO") in rels
    assert ("ORDHDR.ENTRD_BY", "EMPL.EMPNO") in rels
    assert ("ITMCAT.PARENT_CATG", "ITMCAT.CATG") in rels
    # and it falls for coincidences: line numbers 1-5 fit warehouse ids 1-6
    assert ("ORDDTL.LINE_NO", "WHSE.WHSE_ID") in rels


def test_profiler_issues(heldout):
    result = score(run_profiler(heldout), load_truth("heldout"), heldout)
    found = result["issues"]["found"]
    for id_ in ("lines-without-item", "orders-without-customer", "payments-without-order",
                "duplicate-customers", "negative-costs", "future-orders",
                "shipped-before-ordered", "wrong-order-totals", "broken-emails"):
        assert id_ in found
    # these need to know what the columns mean
    for id_ in ("duplicate-vendors", "entered-after-leaving"):
        assert id_ in result["issues"]["missed"]
    assert 0.5 < result["f1"] < 0.9


def test_family():
    assert family("INTEGER") == family("bigint") == "int"
    assert family("character varying(50)") == family("CHAR(2)") == "text"
    assert family("timestamp without time zone") == family("DATE") == "date"
    assert family("numeric(10,2)") == family("DECIMAL(12,2)") == "number"
    assert family("bytea") == "other"


def test_hints_list_candidates_with_their_queries(heldout):
    text = hints(profile(heldout))
    assert "- CUSTMAST.SLSREP -> EMPL.EMPNO (uses" in text
    assert "Query: SELECT" in text


def test_prompts(heldout):
    names = names_only_prompt(heldout)
    assert "CUSTMAST" in names and "CUSTNO" not in names
    shot = single_shot_prompt(heldout, rows=2)
    assert "SLSREP" in shot and "REGN_NM" in shot
    first = json.loads(shot.split("\n\n")[1])
    assert len(first["sample_rows"]) == 2


def test_one_call_baseline_only_gets_the_record_tools(heldout):
    llm = FakeLLM([[
        ("record_relationship", {"from_column": "PMTS.ORDNO", "to_column": "ORDHDR.ORDNO"}),
        ("finish", {"summary": "orders"}),
    ]])
    run = run_one_call(heldout, llm, names_only_prompt(heldout))
    assert len(llm.requests) == 1
    assert [t["name"] for t in llm.requests[0]["tools"]] == [
        "record_relationship", "record_issue", "finish"]
    assert pairs(run.report) == {("PMTS.ORDNO", "ORDHDR.ORDNO")}


def test_report_is_readable_markdown(heldout):
    report = run_profiler(heldout)
    report["summary"] = "An order system."
    text = render(report, heldout, title="Held-out")
    assert text.startswith("# Held-out\n\nAn order system.")
    assert '    ORDHDR }o--|| CUSTMAST : "CUSTNO"' in text
    assert "| `ORDHDR.CUSTNO` | `CUSTMAST.CUSTNO` | 22 |" in text
    assert "### `ORDHDR` (2500 rows)" in text
    assert "| `ORDNO` | INTEGER | PK |  |" in text
    assert "```sql\nSELECT" in text
