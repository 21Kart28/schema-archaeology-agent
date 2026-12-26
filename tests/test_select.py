import sqlite3

import psycopg
import pytest

from schema_archaeology import db as db_module
from schema_archaeology.db import MAX_ROWS, QueryError, QueryTimeout

COUNT_TO = "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < {}) "


def test_select(db):
    result = db.run_select("SELECT id, name FROM artist ORDER BY id LIMIT 2")
    assert result == {
        "columns": ["id", "name"],
        "rows": [(1, "Nina Simone"), (2, "Can")],
        "truncated": False,
    }


def test_a_result_that_fits_exactly_is_not_called_cut(db):
    whole = db.run_select("SELECT id FROM artist ORDER BY id", limit=3)
    assert len(whole["rows"]) == 3 and not whole["truncated"]
    assert db.run_select("SELECT id FROM artist ORDER BY id", limit=2)["truncated"]


@pytest.mark.parametrize(
    "query",
    [
        "select 1 AS n",
        "SELECT 1 AS n;",
        "-- count\n/* one */ SELECT 1 AS n",
        "WITH x AS (SELECT 1 AS n) SELECT n FROM x",
    ],
)
def test_allowed(db, query):
    assert db.run_select(query)["rows"] == [(1,)]


def test_semicolon_and_percent_inside_a_string(db):
    assert db.run_select("SELECT 'a;b %s' AS x")["rows"] == [("a;b %s",)]


@pytest.mark.parametrize(
    "query",
    [
        "",
        "INSERT INTO artist VALUES (9, 'x')",
        "UPDATE artist SET name = 'x'",
        "DELETE FROM artist",
        "DROP TABLE artist",
        "CREATE TABLE x (id INTEGER)",
        "/* SELECT */ DROP TABLE artist",
        "SELECT 1; DROP TABLE artist",
        "SELECT 1; SELECT 2",
        "SELECT 1; COMMIT; DROP TABLE artist",
        "WITH x AS (SELECT 1) DELETE FROM artist",
        "WITH x AS (DELETE FROM artist RETURNING id) SELECT * FROM x",
        "SELECT * FROM missing",
    ],
)
def test_rejected(db, query):
    with pytest.raises(QueryError):
        db.run_select(query)
    # still usable, and nothing changed
    assert db.run_select("SELECT count(*) FROM artist")["rows"] == [(3,)]


def test_row_limit(db):
    query = COUNT_TO.format(500) + "SELECT i FROM n"
    result = db.run_select(query, limit=10)
    assert len(result["rows"]) == 10
    assert result["truncated"]
    assert len(db.run_select(query, limit=10_000)["rows"]) == MAX_ROWS


def test_timeout(db):
    db.timeout = 1
    with pytest.raises(QueryTimeout, match="longer than"):
        db.run_select(COUNT_TO.format(10**12) + "SELECT count(*) FROM n")
    assert db.run_select("SELECT 1")["rows"] == [(1,)]
    # a query that is wrong is not one that ran out of time. The profiler tells them apart
    with pytest.raises(QueryError) as wrong:
        db.run_select("SELECT nope FROM artist")
    assert not isinstance(wrong.value, QueryTimeout)


def test_ctrl_c_during_a_sqlite_query_is_not_just_a_failed_query(sqlite_path, monkeypatch):
    from types import SimpleNamespace

    asked = []

    def clock():
        asked.append(1)
        if len(asked) == 2:
            # the first time is for the deadline. The second comes from inside SQLite, which
            # asks every few thousand steps if the time is up, and that is where Ctrl-C lands
            raise KeyboardInterrupt
        return 0.0

    db = db_module.connect(sqlite_path)
    monkeypatch.setattr(db_module, "time", SimpleNamespace(monotonic=clock))
    with pytest.raises(KeyboardInterrupt):
        db.run_select(COUNT_TO.format(10**6) + "SELECT count(*) FROM n")
    db.close()


def test_sample_rows(db):
    result = db.sample_rows("artist", limit=2)
    assert result["columns"] == ["id", "name"]
    assert len(result["rows"]) == 2
    assert result["truncated"]


def test_sample_rows_odd_table_name(db):
    assert db.sample_rows('Odd "Name')["rows"] == []


def test_sample_rows_only_takes_table_names(db):
    with pytest.raises(QueryError, match="no such table"):
        db.sample_rows("artist; DROP TABLE artist")


def test_sample_rows_other_schema(pg):
    assert pg.sample_rows("sales.orders")["columns"] == ["artist_id"]


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * INTO copy FROM artist",
        "SELECT * FROM artist FOR UPDATE",
        "SELECT set_config('transaction_read_only', 'off', false)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT lo_create(0)",
    ],
)
def test_postgres_side_effects(pg, query):
    with pytest.raises(QueryError):
        pg.run_select(query)


def test_postgres_reader_cannot_write(postgres_url):
    # the role has to hold up without the read-only transaction
    with psycopg.connect(postgres_url, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("DELETE FROM artist")


def test_sqlite_authorizer(sqlite_path, tmp_path):
    db = db_module.connect(sqlite_path)
    db.conn.set_authorizer(db._authorize)
    target = tmp_path / "new.sqlite"
    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        db.conn.execute(f"ATTACH '{target}' AS other")
    assert not target.exists()
    db.close()


@pytest.mark.parametrize("query", [
    "SELECT zeroblob(500000000)",  # half a gigabyte
    # one call to instr() that would run for half a minute, past any timeout
    "SELECT instr(hex(zeroblob(1000000)), hex(zeroblob(500000)) || '1')",
])
def test_sqlite_refuses_huge_values(sqlite_path, query):
    db = db_module.connect(sqlite_path)
    with pytest.raises(QueryError, match="too big"):
        db.run_select(query)
    db.close()


def test_the_reader_role_cannot_read_files_on_the_server(pg):
    # read-only connections allow this, only the role's missing rights stop it
    with pytest.raises(QueryError, match="permission denied"):
        pg.run_select("SELECT pg_read_file('/etc/passwd')")


def test_sqlite_authorizer_is_on_during_a_query(sqlite_path):
    # this passes the SELECT check and only reads, but it isn't a table
    db = db_module.connect(sqlite_path)
    with pytest.raises(QueryError, match="not authorized"):
        db.run_select("SELECT * FROM pragma_database_list")
    db.close()


def test_text_in_another_encoding_does_not_break_the_query(tmp_path):
    path = tmp_path / "old.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE city (name TEXT)")
        conn.execute("INSERT INTO city VALUES (CAST(x'4DFC6E6368656E' AS TEXT)), ('Köln')")  # Latin-1
    db = db_module.connect(str(path))
    assert db.run_select("SELECT name FROM city")["rows"] == [("M\ufffdnchen",), ("Köln",)]
    db.close()
