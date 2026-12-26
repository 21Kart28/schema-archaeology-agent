import json

import pytest

from schema_archaeology import evaluate


@pytest.fixture
def sandbox(tmp_path, heldout_path, monkeypatch):
    """Point the runner at a temporary results folder and the held-out database."""
    monkeypatch.setattr(evaluate, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(evaluate, "ROOT", tmp_path)
    monkeypatch.setattr(evaluate, "DATASETS", {"heldout": heldout_path})
    (tmp_path / "README.md").write_text(
        f"intro\n{evaluate.START}\nold table\n{evaluate.END}\noutro\n", "utf-8")
    return tmp_path


def test_no_llm_systems_run_once_and_are_saved(sandbox):
    spent, failures = evaluate.evaluate(["heldout"], ["name_heuristic", "profiler"], ["m"], 3,
                                        5.0, 60, "medium")
    assert (spent, failures) == (0, 0)
    runs = sorted(p.relative_to(sandbox).as_posix() for p in sandbox.glob("results/*/*/*"))
    assert runs == ["results/heldout/name_heuristic/run1", "results/heldout/profiler/run1"]
    result = json.loads((sandbox / "results/heldout/profiler/run1/score.json").read_text())
    assert 0.5 < result["f1"] < 0.9


def test_existing_runs_are_skipped(sandbox, capsys):
    evaluate.evaluate(["heldout"], ["name_heuristic"], ["m"], 1, 5.0, 60, "medium")
    assert "F1" in capsys.readouterr().out
    evaluate.evaluate(["heldout"], ["name_heuristic"], ["m"], 1, 5.0, 60, "medium")
    assert capsys.readouterr().out == ""


def test_llm_runs_stop_at_the_spending_cap(sandbox, monkeypatch, capsys):
    from schema_archaeology.llm import FakeLLM

    class Paid(FakeLLM):
        model = "claude-opus-5-6"

        def __init__(self, model, effort):
            super().__init__([[("finish", {"summary": "done"})]])

        def complete(self, *args):
            reply = super().complete(*args)
            reply.usage = {"input": 500_000, "output": 0}  # two dollars
            return reply

    monkeypatch.setattr(evaluate, "ClaudeLLM", Paid)
    spent, _ = evaluate.evaluate(["heldout"], ["agent"], ["claude-opus-5-6"], 3, 3.0, 60, "medium")
    # run 1 and run 2 cost $2 each. Run 3 never starts: $4 is past the $3 cap.
    assert spent == 4.0
    assert "run3: spending cap reached" in capsys.readouterr().out
    folder = sandbox / "results/heldout/agent@claude-opus-5-6"
    assert sorted(p.name for p in folder.iterdir()) == ["run1", "run2"]
    assert (folder / "run1/trace.jsonl").exists()


def test_the_ablation_only_loses_the_verifier(sandbox, monkeypatch):
    """The same wrong claims, with and without the check."""
    from schema_archaeology.llm import FakeLLM

    class Careless(FakeLLM):
        def __init__(self, model, effort):
            super().__init__([[
                ("record_relationship", {"from_column": "ORDHDR.CUSTNO",
                                         "to_column": "CUSTMAST.CUSTNO"}),
                ("record_relationship", {"from_column": "ORDHDR.CUSTNO",
                                         "to_column": "VENDOR.VNDR_NO"}),
                ("record_issue", {"table": "VENDOR", "kind": "other", "description": "no name",
                                  "evidence_query": "SELECT VNDR_NO FROM VENDOR WHERE VNAME = ''"}),
                ("finish", {"summary": "done"})]])

    monkeypatch.setattr(evaluate, "ClaudeLLM", Careless)
    evaluate.evaluate(["heldout"], ["agent", "agent_unverified"], ["m"], 1, 5.0, 60, "medium")
    scores = {name: json.loads((sandbox / f"results/heldout/{name}@m/run1/score.json").read_text())
              for name in ("agent", "agent_unverified")}
    assert (scores["agent"]["correct"], scores["agent"]["false"]) == (1, 0)
    assert (scores["agent_unverified"]["correct"], scores["agent_unverified"]["false"]) == (1, 2)


def test_a_run_gets_no_more_than_what_is_left(sandbox, monkeypatch):
    from schema_archaeology.llm import FakeLLM

    class Paid(FakeLLM):
        model = "claude-opus-5-6"

        def __init__(self, model, effort):
            super().__init__([[("list_tables", {})]] * 2 + [[("finish", {"summary": "done"})]])

        def complete(self, *args):
            reply = super().complete(*args)
            reply.usage = {"input": 250_000, "output": 0}  # one dollar, three a run
            return reply

    monkeypatch.setattr(evaluate, "ClaudeLLM", Paid)
    # run 1 spends $3. Run 2 has $1 left, so it's cut off after one step.
    # that is the cap doing its work, not a failure
    assert evaluate.evaluate(["heldout"], ["agent"], ["m"], 2, 4.0, 60, "medium") == (4.0, 0)
    # and a run that was cut off for coming last isn't a result
    folder = sandbox / "results/heldout/agent@m"
    assert (folder / "run1/score.json").exists()
    assert not (folder / "run2/score.json").exists()


def test_full_table_goes_into_results_and_a_short_one_into_the_readme(sandbox):
    evaluate.evaluate(["heldout"], ["name_heuristic", "profiler"], ["m"], 1, 5.0, 60, "medium")
    text = evaluate.write_summary()
    assert "**heldout**" in text
    assert "| name_heuristic | - | 1 | 0.54 |" in text
    readme = (sandbox / "README.md").read_text("utf-8")
    assert readme.startswith("intro\n") and readme.endswith("outro\n")
    assert "old table" not in readme
    assert "| Column names only, no LLM | 0.54 | - | - | - | - |" in readme
    # the wide table only goes into its own file
    assert "Rejected by verifier" not in readme
    assert "Rejected by verifier" in (sandbox / "results/RESULTS.md").read_text("utf-8")
    rows = json.loads((sandbox / "results/summary.json").read_text())
    assert [r["system"] for r in rows] == ["name_heuristic", "profiler"]


def test_mean_and_range_over_runs(sandbox):
    for n, f1 in enumerate([0.5, 0.7, 0.9], 1):
        folder = sandbox / f"results/heldout/agent@m/run{n}"
        folder.mkdir(parents=True)
        blank = {"recall": 0.5, "found": [], "missed": []}
        evaluate.save(folder / "score.json", {
            "f1": f1, "precision": 1, "recall": 0.5, "false": n,
            "relationships": blank, "issues": blank})
        evaluate.save(folder / "report.json", {"rejected": [1] * n,
                                              "run": {"steps": 10 * n, "usd": 0.1 * n}})
    (row,) = evaluate.summarize()
    assert (row["system"], row["model"], row["runs"]) == ("agent", "m", 3)
    assert row["f1"] == pytest.approx(0.7)
    assert (row["f1_min"], row["f1_max"]) == (0.5, 0.9)
    assert row["false_claims"] == 2 and row["rejected"] == 2 and row["steps"] == 20
    assert "| agent | m | 3 | 0.70 (0.50-0.90) |" in evaluate.table([row])


def row(dataset, system, model, runs, f1, low, high, usd=0.0):
    return {"dataset": dataset, "system": system, "model": model, "runs": runs, "f1": f1,
            "f1_min": low, "f1_max": high, "usd": usd}


def test_the_short_table_says_how_many_runs_are_behind_a_number():
    text = evaluate.short_table([
        row("heldout", "profiler", None, 1, 0.71, 0.71, 0.71),
        row("heldout", "agent", "claude-opus-5-6", 3, 0.95, 0.9, 1.0, 0.48),
        row("merged", "agent", "claude-opus-5-6", 1, 0.99, 0.99, 0.99, 1.7),
        row("heldout", "agent", "claude-haiku-5-5", 5, 0.8, 0.8, 0.8, 0.01),
        # in RESULTS.md, not here
        row("heldout", "agent_unverified", "claude-haiku-5-5", 5, 0.8, 0.8, 0.8),
        row("sakila_seeded", "agent", "claude-haiku-5-5", 5, 0.8, 0.8, 0.8),
    ])
    assert text.splitlines()[2:] == [
        "| Data profiler, no LLM | 0.71 | - | - | - | - |",
        "| **Agent**, Haiku 5.5 | 0.80 | - | - | - | 0.01 |",
        "| **Agent**, Opus 5.6 | 0.95 (0.90-1.00) | 0.99 (one run) | - | - | 0.48 |",
        "",
        "Mean of 1 to 5 runs per model and database, with the lowest and highest where "
        "they differ. A dash means not run.",
    ]


def test_only_databases_with_traps_get_a_column_for_them():
    row = {"dataset": "heldout", "system": "agent", "model": "m", "runs": 1, "f1": 1, "f1_min": 1,
           "f1_max": 1, "precision": 1, "recall": 1, "relationship_recall": 1, "issue_recall": 1,
           "false_claims": 0, "rejected": 0, "steps": 5, "usd": 0.5}
    assert "traps" not in evaluate.table([row])
    text = evaluate.table([{**row, "dataset": "merged", "traps": 18, "trapped": 2.5}])
    header, line, cells = text.splitlines()[2:5]
    assert header.endswith("| Fell for traps |") and cells.endswith("| 2.5 of 18 |")
    assert header.count("|") == line.count("|") == cells.count("|")


def test_a_failed_run_does_not_stop_the_others(sandbox, monkeypatch, capsys):
    from schema_archaeology.llm import FakeLLM

    class Flaky(FakeLLM):
        made = 0

        def __init__(self, model, effort):
            super().__init__([[("finish", {"summary": "done"})]])
            Flaky.made += 1
            self.broken = Flaky.made == 1

        def complete(self, *args):
            if self.broken:
                raise RuntimeError("rate limited")
            return super().complete(*args)

    monkeypatch.setattr(evaluate, "ClaudeLLM", Flaky)
    assert evaluate.evaluate(["heldout"], ["agent"], ["m"], 2, 5.0, 60, "medium") == (0, 1)
    assert "run1 hit an API error, spent $0.00. RuntimeError: rate limited" in (
        capsys.readouterr().out)
    folder = sandbox / "results/heldout/agent@m"
    assert not (folder / "run1/score.json").exists()
    assert (folder / "run2/score.json").exists()


def test_the_command_ends_with_1_when_a_run_failed(sandbox, monkeypatch, capsys):
    def broken(db):
        raise RuntimeError("no such column")

    monkeypatch.setattr(evaluate, "run_profiler", broken)
    with pytest.raises(SystemExit) as stopped:
        evaluate.main(["--datasets", "heldout", "--systems", "name_heuristic,profiler"])
    assert stopped.value.code == "1 of the runs failed and are not in the tables"
    out = capsys.readouterr().out
    assert "heldout profiler run1 failed: RuntimeError: no such column" in out
    # the other system's run is saved and in the table
    assert "| name_heuristic | - | 1 | 0.54 |" in out
    evaluate.main(["--datasets", "heldout", "--systems", "name_heuristic"])


def test_a_forced_run_that_fails_doesnt_keep_the_old_score(sandbox, monkeypatch):
    from schema_archaeology.llm import FakeLLM

    class Model(FakeLLM):
        broken = False

        def __init__(self, model, effort):
            super().__init__([[("finish", {"summary": "done"})]])

        def complete(self, *args):
            if self.broken:
                raise RuntimeError("rate limited")
            return super().complete(*args)

    monkeypatch.setattr(evaluate, "ClaudeLLM", Model)
    folder = sandbox / "results/heldout/agent@m/run1"
    evaluate.evaluate(["heldout"], ["agent"], ["m"], 1, 5.0, 60, "medium")
    assert (folder / "score.json").exists()
    Model.broken = True
    evaluate.evaluate(["heldout"], ["agent"], ["m"], 1, 5.0, 60, "medium", force=True)
    # the new trace has replaced the old one, so the old score can't stay
    assert [p.name for p in folder.iterdir()] == ["trace.jsonl"]


def test_a_run_that_spends_its_own_limit_is_a_result():
    report = {"run": {"stopped": "usd"}}
    own, leftover = evaluate.Limits(usd=evaluate.PER_RUN_USD), evaluate.Limits(usd=1.5)
    assert not evaluate.cut_off(report, own)
    assert evaluate.cut_off(report, leftover)
    assert not evaluate.cut_off({"run": {"stopped": "steps"}}, leftover)
    assert not evaluate.cut_off({}, leftover)  # the systems without an LLM


def test_every_database_has_its_place_on_the_results_page():
    assert sorted(evaluate.PAGE_ORDER) == sorted(evaluate.DATASETS)


def test_the_readme_says_how_many_model_runs_there_are_and_what_they_cost(sandbox):
    assert evaluate.bill() == ""
    for folder, run in [("heldout/agent@claude-opus-5-6/run1", {"usd": 0.5}),
                        ("heldout/agent@claude-opus-5-6/run2", {"usd": 0.25}),
                        # the field test's runs are in other folders, and count
                        ("field/nycflights/agent@claude-haiku-5-5/run1", {"usd": 0.014}),
                        ("heldout/profiler/run1", None)]:
        (sandbox / "results" / folder).mkdir(parents=True)
        evaluate.save(sandbox / "results" / folder / "report.json", {"run": run} if run else {})
    assert evaluate.bill() == ("Behind this page are 3 model runs that cost $0.76 together: "
                               "2 with Opus 5.6 ($0.75), 1 with Haiku 5.5 ($0.01).")
    evaluate.write_summary()
    assert "3 model runs" in (sandbox / "README.md").read_text("utf-8")
