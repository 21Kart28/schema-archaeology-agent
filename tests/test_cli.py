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


def test_errors_are_readable(sqlite_path):
    with pytest.raises(SystemExit, match="error: only SELECT"):
        main([sqlite_path, "select", "DROP TABLE artist"])
    with pytest.raises(SystemExit, match="error: no such database"):
        main(["missing.sqlite", "tables"])


def test_profile_writes_a_report(heldout_path, tmp_path, capsys):
    main([heldout_path, "profile", "-o", str(tmp_path / "out")])
    out = capsys.readouterr().out
    assert "ORDHDR.CUSTNO -> CUSTMAST.CUSTNO" in out
    assert "ORDDTL: ITEM_ID points at rows missing from ITEMMAST (49 rows)" in out
    assert (tmp_path / "out" / "report.md").read_text("utf-8").startswith("# Database report")
    assert (tmp_path / "out" / "report.json").exists()


def test_explore_says_why_it_stopped(sqlite_path, tmp_path, capsys, monkeypatch):
    from schema_archaeology import llm

    class NoKey(llm.FakeLLM):
        def __init__(self, model, effort):
            super().__init__([])

        def complete(self, *args):
            raise TypeError("Could not resolve authentication method")

    monkeypatch.setattr(llm, "ClaudeLLM", NoKey)
    main([sqlite_path, "explore", "-o", str(tmp_path / "run")])
    out = capsys.readouterr().out
    assert "stopped on: error" in out and "Could not resolve authentication" in out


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
