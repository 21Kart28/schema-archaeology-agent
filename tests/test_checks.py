"""Checks written from a report, and what running them on changed data says."""

import json
import os
import sqlite3
import sys

import psycopg
import pytest
from conftest import PG_PASSWORD, PG_SERVER

from schema_archaeology import cli
from schema_archaeology.checks import write_checks
from schema_archaeology.db import connect

TABLES = """
CREATE TABLE airport (id INTEGER PRIMARY KEY, code TEXT, closed INTEGER);
CREATE TABLE runway (airport_id INTEGER, pos INTEGER, length INTEGER, code TEXT,
                     PRIMARY KEY (airport_id, pos));
CREATE TABLE visit (airport_code TEXT);
INSERT INTO airport VALUES (1, 'LIM', 0), (2, 'OSL', 0), (3, 'ROM', 1);
INSERT INTO runway VALUES (1, 1, 900, 'LIM'), (1, 2, -5, 'LIM'), (2, 1, 800, 'OSL'),
                          (9, 1, 700, 'XXX');
INSERT INTO visit VALUES ('LIM'), ('OSL');
"""

REPORT = {
    "queries": [
        {"id": "q1", "sql": 'SELECT "airport_id", "pos" FROM runway WHERE "length" < 0; -- short'},
        {"id": "q2", "sql": "SELECT id FROM airport WHERE closed = 1;"},
    ],
    "relationships": [{"from": "runway.airport_id", "to": "airport.id"},
                      {"from": "visit.airport_code", "to": "airport.code"},
                      {"from": "runway.pos", "to": "airport.id", "would_reject": "no"}],
    "issues": [
        {"table": "RUNWAY", "description": "the runway's length\nis negative", "evidence": "q1"},
        {"table": "airport", "description": "closed", "evidence": "q2"},
    ],
    "rejected": [],
}


class Data:
    """A small database that the tests can change."""

    def __init__(self, target, execute):
        self.target = target
        self.execute = execute

    def check(self, folder, capsys):
        """Run the check command. Returns its exit code and its lines by file."""
        capsys.readouterr()
        with pytest.raises(SystemExit) as stop:
            cli.main([self.target, "check", str(folder)])
        lines = capsys.readouterr().out.splitlines()
        return stop.value.code, dict(line.split(maxsplit=1) for line in lines)


@pytest.fixture(params=["sqlite", "postgres"])
def data(request, tmp_path):
    if request.param == "sqlite":
        path = tmp_path / "airports.sqlite"
        conn = sqlite3.connect(path, isolation_level=None)
        conn.executescript(TABLES)
        yield Data(str(path), conn.execute)
        conn.close()
        return
    # its own database, because the other tests share one that must not change
    request.getfixturevalue("postgres_url")  # skips if there is no server
    admin = f"postgresql://postgres:{PG_PASSWORD}@{PG_SERVER}"
    name = f"archaeology_checks_{os.getpid()}"
    with psycopg.connect(f"{admin}/postgres", autocommit=True) as server:
        server.execute(f"DROP DATABASE IF EXISTS {name}")
        server.execute(f"CREATE DATABASE {name}")
        with psycopg.connect(f"{admin}/{name}", autocommit=True) as conn:
            conn.execute(TABLES)
            yield Data(f"postgresql://reader:reader@{PG_SERVER}/{name}", conn.execute)
        server.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def checks(data, tmp_path, capsys):
    """The folder with the checks written from REPORT."""
    (tmp_path / "report.json").write_text(json.dumps(REPORT), "utf-8")
    cli.main([data.target, "checks", str(tmp_path / "report.json"), "-o", str(tmp_path / "checks")])
    assert "wrote 5 checks" in capsys.readouterr().out
    return tmp_path / "checks"


ORPHANS = "01_runway_airport_id.sql"
UNIQUE = "03_airport_code_unique.sql"
NEGATIVE = "04_runway_the_runway_s_length_is_negative.sql"


def test_an_unchanged_database_passes(data, checks, capsys):
    code, lines = data.check(checks, capsys)
    assert code == 0
    assert lines == {ORPHANS: "ok (1 known)", "02_visit_airport_code.sql": "ok", UNIQUE: "ok",
                     NEGATIVE: "ok (1 known)", "05_airport_closed.sql": "ok (1 known)"}


def test_checks_json_has_the_keys_that_were_bad(checks):
    known = {c["file"]: c["known"] for c in json.loads((checks / "checks.json").read_text("utf-8"))}
    assert known[ORPHANS] == [[9, 1]] and known[NEGATIVE] == [[1, 2]] and known[UNIQUE] == []


def test_a_new_orphan_fails_and_is_named_by_its_whole_key(data, checks, capsys):
    data.execute("INSERT INTO runway VALUES (8, 1, 500, 'LIM'), (8, 2, 500, 'LIM')")
    code, lines = data.check(checks, capsys)
    assert code == 1
    assert lines[ORPHANS] == "2 new rows: (8, 1), (8, 2) (1 known)"
    assert lines[NEGATIVE] == "ok (1 known)"


def test_a_row_without_a_primary_key_is_known_by_its_value(data, checks, capsys):
    data.execute("INSERT INTO visit VALUES ('BER')")
    code, lines = data.check(checks, capsys)
    assert (code, lines["02_visit_airport_code.sql"]) == (1, "1 new row: BER")


def test_a_repeated_parent_key_fails(data, checks, capsys):
    data.execute("INSERT INTO airport VALUES (4, 'LIM', 0)")
    code, lines = data.check(checks, capsys)
    assert (code, lines[UNIQUE]) == (1, "1 new row: LIM")


def test_a_fixed_row_doesnt_fail(data, checks, capsys):
    data.execute("DELETE FROM runway WHERE airport_id = 9")
    code, lines = data.check(checks, capsys)
    assert (code, lines[ORPHANS]) == (0, "ok")


def test_a_dropped_column_cant_run_and_outranks_new_rows(data, checks, capsys):
    # the evidence query names it as "length", which SQLite could read as text
    if data.target.endswith(".sqlite") and sys.version_info < (3, 12):
        pytest.skip("Python can't switch that off before 3.12")
    data.execute("ALTER TABLE runway DROP COLUMN length")
    data.execute("INSERT INTO visit VALUES ('BER')")
    code, lines = data.check(checks, capsys)
    assert code == 2
    assert lines[NEGATIVE].startswith("can't run: ") and "length" in lines[NEGATIVE]
    assert lines["02_visit_airport_code.sql"] == "1 new row: BER"


def test_a_dropped_table_cant_run(data, checks, capsys):
    data.execute("DROP TABLE runway")
    code, lines = data.check(checks, capsys)
    assert code == 2 and lines[ORPHANS].startswith("can't run: ")
    assert lines[UNIQUE] == "ok"


def test_the_description_stays_inside_the_comment(checks):
    # it has a quote and a line break in it
    assert (checks / NEGATIVE).read_text("utf-8").splitlines()[:3] == [
        "-- runway: the runway's length", "-- is negative",
        "-- Returns the bad rows. There were 1 when this was written."]


@pytest.mark.parametrize("write", [
    "DELETE FROM airport", "SELECT 1; DELETE FROM airport",
    "WITH gone AS (DELETE FROM airport RETURNING id) SELECT id FROM gone"])
def test_a_check_cant_write(data, checks, capsys, write):
    (checks / UNIQUE).write_text(write, "utf-8")
    code, lines = data.check(checks, capsys)
    assert code == 2 and lines[UNIQUE].startswith("can't run: ")
    assert data.execute("SELECT count(*) FROM airport").fetchone() == (3,)


def test_a_check_that_never_ran_doesnt_look_like_new_rows(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main([str(tmp_path / "gone.sqlite"), "check", str(tmp_path)])
    assert stop.value.code == 2
    assert "no such database" in capsys.readouterr().err


def test_checks_from_a_real_profile_pass_on_the_same_data(heldout_path, tmp_path, capsys):
    from schema_archaeology.profiler import run_profiler

    db = connect(heldout_path)
    report = run_profiler(db)
    written = write_checks(db, report, tmp_path)
    db.close()
    code, lines = Data(heldout_path, None).check(tmp_path, capsys)
    assert code == 0 and len(lines) == written >= len(report["relationships"] + report["issues"])
