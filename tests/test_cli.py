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


def test_mcp_without_the_extra_says_what_to_install(sqlite_path, monkeypatch):
    # None in sys.modules makes Python act as if the package isn't there
    monkeypatch.setitem(sys.modules, "mcp", None)
    monkeypatch.delitem(sys.modules, "schema_archaeology.mcp_server", raising=False)
    with pytest.raises(SystemExit, match="pip install"):
        main([sqlite_path, "mcp"])
