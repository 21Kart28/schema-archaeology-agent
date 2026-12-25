"""The town's back office, its answer key and its traps have to agree with each other.

The same checks as in test_merged.py, for scripts/make_fresh.py.
"""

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

TRUTH = load_truth("fresh")
ROW_TRAPS = [t for t in TRUTH["traps"] if "query" in t]


def rows(db, query):
    return {tuple(r) for r in db.run_select(query, 100_000, 100_000)["rows"]}


def same_rows(a, b):
    """The scorer's test for "these two are about the same rows"."""
    width = min(len(next(iter(a))), len(next(iter(b))))
    return overlap(a, {row[:width] for row in b}) >= 0.5


def single_keys(db):
    """Every column that identifies a row by itself: primary keys, and the
    two second keys that some references use."""
    keys = ["parcl.apn", "tMtr.RadioNo"]
    for table in db.list_tables():
        info = db.describe_table(table["name"])
        if len(info["primary_key"]) == 1:
            keys.append(f"{table['name']}.{info['primary_key'][0]}")
    return keys


def test_build_is_reproducible(fresh_path, tmp_path):
    import make_fresh

    again = make_fresh.main(tmp_path / "again.sqlite")
    digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()  # noqa: E731
    assert digest(again) == digest(fresh_path)


def test_the_database_is_frozen(fresh_path):
    """Changing the exam after a model has taken it would spoil the comparison.
    If this fails, every result on fresh has to be run again."""
    conn = sqlite3.connect(fresh_path)
    content = "\n".join(conn.iterdump())
    conn.close()
    assert hashlib.sha256(content.encode()).hexdigest().startswith("eeb55da74c2cf73f")


def test_size_and_no_declared_foreign_keys(fresh):
    tables = fresh.list_tables()
    assert len(tables) == 28
    assert all(fresh.describe_table(t["name"])["foreign_keys"] == [] for t in tables)
    total = sum(fresh.run_select(f"SELECT count(*) FROM {t['name']}")["rows"][0][0] for t in tables)
    assert 60_000 <= total <= 120_000
    assert (len(TRUTH["relationships"]), len(TRUTH["issues"]), len(TRUTH["traps"])) == (48, 20, 10)
    assert {i["kind"] for i in TRUTH["issues"]} == {"orphan", "duplicate", "bad_value", "mismatch"}
    assert all(i["why"] for i in TRUTH["issues"] + TRUTH["traps"])


@pytest.mark.parametrize("rel", TRUTH["relationships"], ids=lambda r: r["from"])
def test_relationship_holds(fresh, rel):
    assert check_relationship(fresh, rel["from"], rel["to"]).ok


@pytest.mark.parametrize("rel", TRUTH["relationships"], ids=lambda r: r["from"])
def test_the_data_settles_which_table_it_is(fresh, rel):
    """If a column fits another key too, the answer key has to prove its choice
    from the rows. The only exception is a column with exactly the name of the
    key it refers to."""
    if "proof" in rel:
        right, wrong = fresh.run_select(rel["proof"])["rows"][0]
        assert right >= 0.95 and wrong <= 0.5
        assert check_relationship(fresh, rel["from"], rel["rival"]).ok, "not a real rival"
        return
    fits = [k for k in single_keys(fresh)
            if k not in (rel["from"], rel["to"]) and check_relationship(fresh, rel["from"], k).ok]
    assert not fits or rel["from"].split(".")[1] == rel["to"].split(".")[1]


@pytest.mark.parametrize("item", TRUTH["issues"] + TRUTH["allowed"] + ROW_TRAPS,
                         ids=lambda i: i.get("id") or i["description"][:40])
def test_rows_are_there(fresh, item):
    assert len(rows(fresh, item["query"])) == item["rows"]


def test_the_scorer_can_tell_everything_apart(fresh):
    """No issue is mistaken for another one, and no trap or allowed finding
    covers the same rows as an issue."""
    found = [(i.get("id", i["description"]), i["table"], rows(fresh, i["query"]), kind)
             for kind in ("issues", "allowed", "traps") for i in TRUTH[kind] if "query" in i]
    for n, (a, table_a, rows_a, kind_a) in enumerate(found):
        for b, table_b, rows_b, kind_b in found[n + 1:]:
            if table_a != table_b or kind_a == kind_b == "allowed":
                continue
            assert not same_rows(rows_a, rows_b), (a, b)
            if kind_a == kind_b == "issues":
                assert not rows_a & rows_b, (a, b)


def test_every_explanation_is_in_the_database_and_readable(fresh):
    """The model sees long values cut off. What explains a trap must fit."""
    for query in ("SELECT txt FROM memo", "SELECT dsc FROM cds"):
        assert all(len(text) <= MAX_CELL for (text,) in rows(fresh, query))


# What the answer key's reasons rely on, trap by trap: (words in the note or the
# code table, rows that would be left without an explanation).
EXPLAINED = [
    ("rolled over from 99999", """
        SELECT ReadKey FROM (SELECT *, lag(ReadVal) OVER (PARTITION BY MtrRef ORDER BY ReadDt) AS
        last FROM tRead) WHERE ReadVal < last AND ReadCd != 'O'""", 6),
    ("need no inspection", """
        SELECT pno FROM pmts WHERE pst = 'F' AND ptyp != 'FN'
        AND pno NOT IN (SELECT pno FROM insp WHERE ityp = 'FIN' AND res = 'P')""", 6),
    ("Old permits stay", """
        SELECT pno FROM pmts JOIN parcl USING (pid) WHERE st = 'R' AND issdt > stdt""", 5),
    ("0 means nothing is built", """
        SELECT ino FROM insp JOIN pmts USING (pno) JOIN parcl USING (pid)
        WHERE yrblt = 0 AND ptyp NOT IN ('GR', 'FN')""", 0),
    ("several groups at the same time", """
        SELECT DISTINCT a.BkgNo FROM tBkg a JOIN tBkg b USING (FacKey) JOIN tFac USING (FacKey)
        WHERE Shr = 'N' AND a.BkgNo != b.BkgNo AND a.StartTs < b.EndTs AND b.StartTs < a.EndTs
        AND a.BkgSt = 'C' AND b.BkgSt = 'C'""", 10),
    ("One card payment can cover several bills", """
        SELECT a.RcptNo FROM tRcpt a JOIN tRcpt b ON b.AuthNo = a.AuthNo AND b.RcptNo != a.RcptNo
        WHERE a.RefNo = b.RefNo""", 10),
    ("vinv is the contract number", """
        SELECT vch FROM vchr WHERE vknd != 'S' GROUP BY vno, vinv HAVING count(*) > 1""", 0),
    ("The check is amt less ret", """
        SELECT ckno FROM chk JOIN vchr USING (vch) WHERE chk.amt != vchr.amt - ret""", 5),
    ("The fine doubles", """
        SELECT CiteNo FROM tCite JOIN tOffense USING (OffCd)
        WHERE FineAmt != Fine * CASE Rep WHEN 'Y' THEN 2 ELSE 1 END""", 5),
    ("the bill, permit, citation or booking", """
        SELECT RcptNo FROM tRcpt WHERE NOT CASE Src
          WHEN 'U' THEN RefNo IN (SELECT BillNo FROM tBill)
          WHEN 'P' THEN RefNo IN (SELECT pno FROM pmts)
          WHEN 'C' THEN RefNo IN (SELECT CiteNo FROM tCite)
          WHEN 'R' THEN RefNo IN (SELECT BkgNo FROM tBkg) END""", 0),
]


@pytest.mark.parametrize("words, unexplained, count", EXPLAINED, ids=lambda v: str(v)[:25])
def test_the_database_explains_every_trap(fresh, words, unexplained, count):
    texts = rows(fresh, "SELECT txt FROM memo UNION ALL SELECT dsc FROM cds")
    assert any(words in text for (text,) in texts)
    assert len(rows(fresh, unexplained)) == count


def test_most_columns_fit_several_keys(fresh):
    """The number in docs/benchmark.md: 32 of the 48 fit five or more primary
    keys perfectly, besides the one they can't refer to, their own."""
    keys = [k for k in single_keys(fresh) if k not in ("parcl.apn", "tMtr.RadioNo")]
    crowded = 0
    for rel in TRUTH["relationships"]:
        checks = [check_relationship(fresh, rel["from"], key) for key in keys
                  if key != rel["from"]]
        crowded += sum(c.ok and c.stats["orphans"] == 0 for c in checks) >= 5
    assert crowded == 32


def test_code_columns_are_not_references(fresh):
    """The same as in merged: a code alone doesn't identify a row of the code table."""
    for column, codes in [("pmts.pst", "cds.cd"), ("tBill.BillSt", "cds.cd"),
                          ("tAcct.RateCd", "tRate.RateCd")]:
        assert "isn't unique" in check_relationship(fresh, column, codes).reason


def claims_for_everything():
    calls = [("record_relationship", {"from_column": r["from"], "to_column": r["to"]})
             for r in TRUTH["relationships"]]
    return calls + [("record_issue", {k: i[k] for k in ("table", "kind", "description")}
                     | {"evidence_query": i["query"]}) for i in TRUTH["issues"]]


def test_perfect_run_scores_one(fresh):
    turn = claims_for_everything() + [("finish", {"summary": "a town's back office"})]
    run = run_agent(fresh, FakeLLM([turn]))
    assert run.stopped == "finish" and run.report["rejected"] == []
    result = score(run.report, TRUTH, fresh)
    assert (result["correct"], result["false"], result["missed"]) == (68, 0, 0)
    assert (result["traps"], result["trapped"]) == (10, [])


# Correct claims written differently from the answer key: one row per pair, a
# different test, or the evidence from another table.
OTHER_WAYS = [
    ("readings-run-backwards", "tRead", """
        SELECT r.ReadKey FROM tRead r JOIN tMtr m ON m.RadioNo = r.MtrRef JOIN tBill b
        ON b.MtrKey = m.MtrKey AND substr(b.BillDt, 1, 7) = substr(r.ReadDt, 1, 7)
        WHERE b.CurrRead > r.ReadVal AND b.BillCd = 'R' AND b.BillSt = 'P'"""),
    # follows the note word for word, so the reissued bills whose original is
    # still open are in it too
    ("water-billed-twice", "tBill", """
        SELECT BillNo FROM (SELECT *, lag(CurrRead) OVER w AS last, lag(MtrKey) OVER w AS meter
        FROM tBill WHERE BillSt != 'X' WINDOW w AS (PARTITION BY AcctNo ORDER BY BillDt, BillNo))
        WHERE PrevRead != last AND MtrKey = meter"""),
    # one row per meter instead of per account
    ("water-billed-twice", "tBill", """
        SELECT BillNo FROM (SELECT *, lag(CurrRead) OVER (PARTITION BY MtrKey ORDER BY BillDt)
        AS last FROM tBill WHERE BillNo NOT IN
          (SELECT RebillOf FROM tBill WHERE RebillOf IS NOT NULL))
        WHERE PrevRead < last AND PrevRead + Usage = CurrRead"""),
    ("billed-after-closing", "tBill", """
        SELECT b.BillNo FROM tBill b JOIN tBill f ON f.AcctNo = b.AcctNo AND f.BillCd = 'F'
        WHERE b.BillDt > f.BillDt"""),
    ("finalled-after-a-failed-final", "pmts", """
        SELECT p.pno FROM pmts p JOIN insp i ON i.pno = p.pno AND i.idt = p.findt
        WHERE i.res = 'F'"""),
    ("invoice-paid-twice", "vchr", """
        SELECT max(vch) FROM vchr WHERE vknd = 'R' GROUP BY vno, amt HAVING count(*) > 1"""),
    ("check-is-not-the-voucher", "chk", """
        SELECT ckno FROM chk JOIN vchr USING (vch) WHERE vknd != 'C' AND chk.amt != vchr.amt"""),
    ("double-booked", "tBkg", """
        SELECT max(a.BkgNo, b.BkgNo) FROM tBkg a JOIN tBkg b ON a.FacKey = b.FacKey
        AND a.BkgNo < b.BkgNo AND a.StartTs < b.EndTs AND b.StartTs < a.EndTs
        JOIN tFac f ON f.FacKey = a.FacKey WHERE Shr = 'N' AND a.BkgSt = 'C' AND b.BkgSt = 'C'"""),
    ("card-charged-twice", "tRcpt", """
        SELECT max(RcptNo) FROM tRcpt WHERE Tender = 'CC' GROUP BY AuthNo, RefNo
        HAVING count(*) > 1"""),
]


@pytest.mark.parametrize("issue, table, query", OTHER_WAYS, ids=lambda v: v if "-" in v else "")
def test_other_ways_to_write_a_claim_count_too(fresh, issue, table, query):
    box = Toolbox(fresh)
    box.call("record_issue", {"table": table, "kind": "other", "description": "",
                              "evidence_query": query})
    assert score(box.report, TRUTH, fresh)["issues"]["found"] == [issue]


def test_allowed_findings_count_neither_way(fresh):
    turn = claims_for_everything() + [
        ("record_issue", {"table": a["table"], "kind": "other", "description": a["description"],
                          "evidence_query": a["query"]}) for a in TRUTH["allowed"]]
    result = score(run_agent(fresh, FakeLLM([turn])).report, TRUTH, fresh)
    assert result["f1"] == 1
    assert len(result["issues"]["allowed"]) == len(TRUTH["allowed"])


def test_every_trap_catches_a_careless_reader(fresh):
    """All ten claims get past the verifier, and all ten are false."""
    calls = []
    for trap in TRUTH["traps"]:
        if "query" in trap:
            calls.append(("record_issue", {"table": trap["table"], "kind": "other",
                                           "description": trap["description"],
                                           "evidence_query": trap["query"]}))
        else:
            calls.append(("record_relationship", {"from_column": trap["from"],
                                                  "to_column": "tBill.BillNo"}))
    run = run_agent(fresh, FakeLLM([calls]))
    assert run.report["rejected"] == []
    result = score(run.report, TRUTH, fresh)
    assert result["trapped"] == sorted(t["id"] for t in TRUTH["traps"])
    assert (result["correct"], result["false"]) == (0, 10)


def test_tool_output_stays_small_enough(fresh):
    box = Toolbox(fresh)
    text, _ = box.call("list_tables", {})
    assert len(json.loads(text)) == 28 and len(text) < 3_000
    widest = max(len(box.call("describe_table", {"table": t["name"]})[0])
                 for t in fresh.list_tables())
    assert widest < 2_000
    text, _ = box.call("run_select", {"query": "SELECT * FROM tBill", "limit": 50_000})
    assert len(json.loads(text)["rows"]) == MAX_MODEL_ROWS and len(text) < 10_000
    assert len(single_shot_prompt(fresh)) < 40_000


@pytest.mark.parametrize("item", TRUTH["conditional"], ids=lambda c: c["to"])
def test_a_condition_makes_the_reference_true(fresh, item):
    """With it the claim passes, and the rows prove that it's this table."""
    assert check_relationship(fresh, item["from"], item["to"], item["when"]).ok
    assert check_relationship(fresh, item["from"], item["rival"], item["when"]).ok
    right, wrong = fresh.run_select(item["proof"])["rows"][0]
    assert right >= 0.95 and wrong <= 0.05


def test_conditional_claims_count_neither_way(fresh):
    calls = [("record_relationship", {"from_column": c["from"], "to_column": c["to"],
                                      "when": c["when"]}) for c in TRUTH["conditional"]]
    report = run_system("agent_v2", fresh, FakeLLM([claims_for_everything() + calls]),
                        Trace(), Limits())
    result = score(report, TRUTH, fresh)
    assert (result["f1"], result["false"], result["trapped"]) == (1, 0, [])
    assert len(result["relationships"]["conditional"]) == len(TRUTH["conditional"]) == 4
