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
