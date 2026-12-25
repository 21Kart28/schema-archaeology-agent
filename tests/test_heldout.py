"""The held-out database and its answer key have to agree with each other."""

import hashlib
from pathlib import Path

import pytest

from schema_archaeology.agent import run_agent
from schema_archaeology.llm import FakeLLM
from schema_archaeology.score import load_truth, score
from schema_archaeology.verify import check_relationship

TRUTH = load_truth("heldout")


def count(db, query):
    return db.run_select(f"SELECT count(*) FROM ({query}) q")["rows"][0][0]


def test_build_is_reproducible(heldout_path, tmp_path):
    import make_heldout

    again = make_heldout.main(tmp_path / "again.sqlite")
    digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()  # noqa: E731
    assert digest(again) == digest(heldout_path)


def test_no_foreign_keys_are_declared(heldout):
    tables = heldout.list_tables()
    assert len(tables) == 13
    assert all(heldout.describe_table(t["name"])["foreign_keys"] == [] for t in tables)


@pytest.mark.parametrize("rel", TRUTH["relationships"], ids=lambda r: r["from"])
def test_relationship_holds(heldout, rel):
    assert check_relationship(heldout, rel["from"], rel["to"]).ok


@pytest.mark.parametrize("item", TRUTH["issues"] + TRUTH["allowed"],
                         ids=lambda i: i.get("id") or i["description"][:40])
def test_issue_exists(heldout, item):
    assert count(heldout, item["query"]) == item["rows"]


def test_planted_problems_do_not_share_rows(heldout):
    """Two issues on the same rows couldn't be told apart by the scorer."""
    rows = {}
    for issue in TRUTH["issues"]:
        found = {tuple(r) for r in heldout.run_select(issue["query"], 10_000, 10_000)["rows"]}
        rows[issue["id"]] = (issue["table"], found)
    ids = sorted(rows)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if rows[a][0] == rows[b][0]:
                assert not rows[a][1] & rows[b][1], (a, b)


def perfect_script():
    """What a model that knew every answer would do, as a FakeLLM script."""
    claims = [("record_relationship", {"from_column": r["from"], "to_column": r["to"]})
              for r in TRUTH["relationships"]]
    claims += [("record_issue", {"table": i["table"], "kind": i["kind"],
                                 "description": i["description"], "evidence_query": i["query"]})
               for i in TRUTH["issues"]]
    return [[("list_tables", {})], claims, [("finish", {"summary": "a parts distributor"})]]


def test_perfect_run_scores_one(heldout):
    """The whole pipeline end to end: loop, tools, verifier, report, scorer."""
    run = run_agent(heldout, FakeLLM(perfect_script()))
    assert run.stopped == "finish"
    assert run.report["rejected"] == []
    result = score(run.report, TRUTH, heldout)
    assert result["f1"] == 1
    assert (result["correct"], result["false"], result["missed"]) == (35, 0, 0)


def test_wrong_claims_lower_precision_and_missing_ones_lower_recall(heldout):
    script = perfect_script()
    script[1] = script[1][:30] + [
        # fits the data (line numbers 1-5 are all warehouse ids) but isn't a relationship
        ("record_relationship", {"from_column": "ORDDTL.LINE_NO", "to_column": "WHSE.WHSE_ID"}),
        # returns real rows, but nothing is wrong with them
        ("record_issue", {"table": "VENDOR", "kind": "other", "description": "Canadian vendors",
                          "evidence_query": "SELECT VNDR_NO FROM VENDOR WHERE CNTRY = 'CA'"}),
    ]
    result = score(run_agent(heldout, FakeLLM(script)).report, TRUTH, heldout)
    assert (result["correct"], result["false"], result["missed"]) == (30, 2, 5)
    assert result["precision"] == 30 / 32
    assert result["recall"] == 30 / 35
    assert result["f1"] == pytest.approx(2 * 30 / (2 * 30 + 2 + 5))


def test_allowed_findings_count_neither_way(heldout):
    script = perfect_script()
    script[1].append(("record_issue", {
        "table": "EMPL", "kind": "mismatch", "description": "left but still entering orders",
        "evidence_query": """SELECT DISTINCT e.EMPNO FROM EMPL e JOIN ORDHDR o
                             ON o.ENTRD_BY = e.EMPNO WHERE o.ORD_DT > e.TERM_DT"""}))
    result = score(run_agent(heldout, FakeLLM(script)).report, TRUTH, heldout)
    assert result["f1"] == 1
    assert len(result["issues"]["allowed"]) == 1 and result["issues"]["unmatched"] == []
