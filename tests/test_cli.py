import json
import sys

import pytest

from schema_archaeology.cli import main


def test_tables(sqlite_path, capsys):
    main([sqlite_path, "tables"])
    assert "album_names  view" in capsys.readouterr().out


def test_describe(sqlite_path, capsys):
    main([sqlite_path, "describe", "album"])
    out = capsys.readouterr().out
    assert "primary key: id" in out
    assert "artist_id -> artist (id)" in out


def test_sample(sqlite_path, capsys):
    main([sqlite_path, "sample", "artist", "-n", "1"])
    out = capsys.readouterr().out
    assert "Nina Simone" in out
    assert "(first 1 rows)" in out


def test_select(sqlite_path, capsys):
    main([sqlite_path, "select", "SELECT NULL AS a, 'two\nlines' AS b"])
    assert capsys.readouterr().out.splitlines()[-1] == "NULL  two lines"


def test_python_m_runs_the_command_line(sqlite_path):
    import subprocess

    for module in ("schema_archaeology", "schema_archaeology.cli"):
        out = subprocess.run([sys.executable, "-m", module, sqlite_path, "tables"],
                             capture_output=True, text=True)
        assert "album_names  view" in out.stdout


def test_errors_are_readable(sqlite_path):
    with pytest.raises(SystemExit, match="error: only SELECT"):
        main([sqlite_path, "select", "DROP TABLE artist"])
    with pytest.raises(SystemExit, match="error: no such database"):
        main(["missing.sqlite", "tables"])


def test_a_file_that_is_no_database_is_a_readable_error(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("not a database, but long enough to be read as one\n" * 10)
    for command in (["tables"], ["profile"], ["describe", "x"]):
        with pytest.raises(SystemExit, match="error: file is not a database"):
            main([str(path), *command])


def test_profile_writes_a_report(heldout_path, tmp_path, capsys):
    main([heldout_path, "profile", "-o", str(tmp_path / "out")])
    out = capsys.readouterr().out
    assert "ORDHDR.CUSTNO -> CUSTMAST.CUSTNO" in out
    assert "ORDDTL: ITEM_ID points at rows missing from ITEMMAST (49 rows)" in out
    assert (tmp_path / "out" / "report.md").read_text("utf-8").startswith("# Database report")
    assert (tmp_path / "out" / "report.json").exists()


def test_a_file_where_the_output_folder_should_be_is_a_readable_error(sqlite_path, tmp_path):
    (tmp_path / "out").write_text("not a folder", "utf-8")
    with pytest.raises(SystemExit, match="error: .*out"):
        main([sqlite_path, "profile", "-o", str(tmp_path / "out")])


@pytest.mark.parametrize("content", ["not json", "[]", '{"relationships": []}'])
def test_checks_says_when_the_file_is_no_report(sqlite_path, tmp_path, content):
    (tmp_path / "report.json").write_text(content, "utf-8")
    with pytest.raises(SystemExit, match="isn't a report.json"):
        main([sqlite_path, "checks", str(tmp_path / "report.json"), "-o", str(tmp_path / "c")])


def test_check_with_a_broken_list_exits_2_not_1(sqlite_path, tmp_path, capsys):
    (tmp_path / "checks.json").write_text("[", "utf-8")
    with pytest.raises(SystemExit) as stopped:
        main([sqlite_path, "check", str(tmp_path)])
    # 1 would tell a CI job that there are new bad rows
    assert stopped.value.code == 2
    assert "checks.json isn't what `checks` wrote" in capsys.readouterr().err


CLAIM = ("record_relationship", {"from_column": "album.artist_id", "to_column": "artist.id"})
FINISH = ("finish", {"summary": ""})


class Broken:
    """Answers with the given replies, then fails the way the SDK does."""

    def __init__(self, *replies):
        from schema_archaeology.llm import FakeLLM

        self.fake, self.left = FakeLLM(list(replies)), len(replies)
        self.model = self.fake.model

    def complete(self, *args):
        if not self.left:
            raise TypeError("Could not resolve authentication method")
        self.left -= 1
        return self.fake.complete(*args)


def test_explore_without_a_key_says_so_and_writes_no_report(sqlite_path, tmp_path, monkeypatch):
    from schema_archaeology import llm

    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: Broken())
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY set.*\n.*Could not resolve"):
        main([sqlite_path, "explore", "-o", str(tmp_path / "run")])
    assert not (tmp_path / "run" / "report.md").exists()
    # and the next try, with the key, isn't told that the folder already holds a run
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM([[FINISH]]))
    main([sqlite_path, "explore", "-o", str(tmp_path / "run")])
    assert (tmp_path / "run" / "report.md").exists()


def test_explore_keeps_what_it_has_when_a_later_call_fails(sqlite_path, tmp_path, capsys, monkeypatch):
    from schema_archaeology import llm

    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: Broken([("list_tables", {})]))
    main([sqlite_path, "explore", "-o", str(tmp_path / "run")])
    out = capsys.readouterr().out
    assert "stopped on: error. 1 steps" in out and "Could not resolve authentication" in out
    assert (tmp_path / "run" / "report.md").exists()


def test_explore_does_not_write_over_an_earlier_run(sqlite_path, tmp_path, monkeypatch):
    from schema_archaeology import llm

    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM([[CLAIM], [FINISH]]))
    run = ["explore", "-o", str(tmp_path / "run")]
    main([sqlite_path, *run])
    paid_for = (tmp_path / "run" / "trace.jsonl").read_text("utf-8")
    with pytest.raises(SystemExit, match="already holds a run"):
        main([sqlite_path, *run])
    assert (tmp_path / "run" / "trace.jsonl").read_text("utf-8") == paid_for
    # it finished, so there is nothing to go on with either
    with pytest.raises(SystemExit, match="holds no run that could go on"):
        main([sqlite_path, *run, "--resume"])
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM([[FINISH]]))
    main([sqlite_path, *run, "--force"])
    report = json.loads((tmp_path / "run" / "report.json").read_text("utf-8"))
    assert report["relationships"] == [] and report["run"]["steps"] == 1


def test_a_run_that_hit_its_limit_says_how_to_go_on_and_does(sqlite_path, tmp_path, capsys,
                                                             monkeypatch):
    from schema_archaeology import llm

    run = ["explore", "-o", str(tmp_path / "run")]
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM([[CLAIM]] * 9))
    main([sqlite_path, *run, "--steps", "1"])
    out = capsys.readouterr().out
    assert "stopped on: steps. 1 steps" in out
    assert out.strip().endswith("run the same command again with --resume and a higher --steps.")

    # version 2 is another agent, and the notebook of version 1 has no ids for it
    with pytest.raises(SystemExit, match="another model, prompt or set of tools"):
        main([sqlite_path, *run, "--resume", "--v2"])
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM([[FINISH]]))
    main([sqlite_path, *run, "--resume", "--steps", "5"])
    assert "stopped on: finish. 2 steps" in capsys.readouterr().out
    report = json.loads((tmp_path / "run" / "report.json").read_text("utf-8"))
    assert [r["from"] for r in report["relationships"]] == ["album.artist_id"]
    assert not (tmp_path / "run" / "state.json").exists()


def test_ctrl_c_keeps_what_was_recorded_and_the_run_can_go_on(sqlite_path, tmp_path, capsys,
                                                             monkeypatch):
    from schema_archaeology import llm

    class Interrupted(llm.FakeLLM):
        def complete(self, *args):
            if len(self.requests) == 1:
                raise KeyboardInterrupt
            return super().complete(*args)

    run = ["explore", "-o", str(tmp_path / "run")]
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: Interrupted([[CLAIM]]))
    with pytest.raises(SystemExit) as stopped:
        main([sqlite_path, *run])
    assert stopped.value.code == 130
    report = json.loads((tmp_path / "run" / "report.json").read_text("utf-8"))
    assert [r["from"] for r in report["relationships"]] == ["album.artist_id"]
    out = capsys.readouterr().out
    assert "interrupted" in out and "again with --resume." in out

    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM([[FINISH]]))
    main([sqlite_path, *run, "--resume"])
    report = json.loads((tmp_path / "run" / "report.json").read_text("utf-8"))
    assert len(report["relationships"]) == 1 and report["run"]["stopped"] == "finish"
    assert report["run"]["steps"] == 2


def test_ctrl_c_before_the_first_step_is_done_leaves_nothing(sqlite_path, tmp_path, monkeypatch):
    from schema_archaeology import llm

    class AtOnce(llm.FakeLLM):
        def complete(self, *args):
            raise KeyboardInterrupt

    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: AtOnce([]))
    with pytest.raises(SystemExit):
        main([sqlite_path, "explore", "-o", str(tmp_path / "run")])
    assert sorted(p.name for p in (tmp_path / "run").iterdir()) == ["trace.jsonl"]


def test_explore_without_the_extra_says_what_to_install(sqlite_path, tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)
    with pytest.raises(SystemExit, match="pip install"):
        main([sqlite_path, "explore", "-o", str(tmp_path / "run")])


def test_explore_with_an_unknown_model_is_readable(sqlite_path, tmp_path):
    with pytest.raises(SystemExit, match="no price for claude-1"):
        main([sqlite_path, "explore", "-o", str(tmp_path / "run"), "--model", "claude-1"])


@pytest.mark.parametrize("flags, answer", [([], "accepted."), (["--v2"], "accepted as r1 (")])
def test_explore_uses_version_1_unless_told_otherwise(sqlite_path, tmp_path, capsys, monkeypatch,
                                                     flags, answer):
    from schema_archaeology import llm

    claim = {"from_column": "album.artist_id", "to_column": "artist.id"}
    script = [[("record_relationship", claim)], [("retract_claim", {"id": "r1", "reason": "x"})],
              [("finish", {"summary": ""})]]
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM(script))
    main([sqlite_path, "explore", "-o", str(tmp_path / "run"), *flags])
    trace = (tmp_path / "run" / "trace.jsonl").read_text("utf-8")
    assert f'"result": "{answer}' in trace
    out = capsys.readouterr().out
    if flags:
        assert out.startswith("0 relationships") and "1 claims taken back" in out
    else:
        assert out.startswith("1 relationships") and "no such tool: retract_claim" in trace


def test_explore_can_be_told_to_read_the_notes_first(sqlite_path, tmp_path, monkeypatch):
    from schema_archaeology import llm
    from schema_archaeology.agent import SYSTEM_NOTES

    fake = llm.FakeLLM([[("finish", {"summary": ""})]])
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: fake)
    main([sqlite_path, "explore", "-o", str(tmp_path / "run"), "--notes"])
    assert fake.requests[0]["system"] == SYSTEM_NOTES
    with pytest.raises(SystemExit):
        main([sqlite_path, "explore", "--notes", "--v2"])


def test_mcp_without_the_extra_says_what_to_install(sqlite_path, monkeypatch):
    # None in sys.modules makes Python act as if the package isn't there
    monkeypatch.setitem(sys.modules, "mcp", None)
    monkeypatch.delitem(sys.modules, "schema_archaeology.mcp_server", raising=False)
    with pytest.raises(SystemExit, match="pip install"):
        main([sqlite_path, "mcp"])


@pytest.mark.parametrize("flags, v2", [([], False), (["--v2"], True)])
def test_mcp_offers_version_1_unless_told_otherwise(sqlite_path, monkeypatch, flags, v2):
    server = pytest.importorskip("schema_archaeology.mcp_server", exc_type=ImportError)
    asked = []
    monkeypatch.setattr(server, "run", lambda db, v2: asked.append(v2))
    main([sqlite_path, "mcp", *flags])
    assert asked == [v2]
