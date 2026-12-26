"""A Postgres role that may read only part of a database, and one that may do too much.

docs/least-privilege.md tells a user to make a role like `clerk` here.
"""

import os

import psycopg
import pytest

from schema_archaeology.cli import main
from schema_archaeology.db import QueryError, connect
from schema_archaeology.profiler import profile, run_profiler
from schema_archaeology.report import render

ROLE = f"clerk_{os.getpid()}"  # roles belong to the server, not to the test database


@pytest.fixture(scope="module")
def clerk_url(postgres_url, postgres_admin):
    with psycopg.connect(postgres_admin) as conn:
        conn.execute(f"""
            CREATE SCHEMA crm; CREATE SCHEMA billing; CREATE SCHEMA hr;
            CREATE TABLE hr.staff (id integer PRIMARY KEY, salary integer);
            CREATE TABLE crm.customer (id integer PRIMARY KEY, name text, email text, ssn text,
                                       country text);
            CREATE TABLE billing.invoice (id integer PRIMARY KEY, customer_id integer,
                                          staff_id integer REFERENCES hr.staff, amount numeric);
            CREATE TABLE billing.event (id integer, day date, invoice_id integer,
                                        PRIMARY KEY (id, day)) PARTITION BY RANGE (day);
            CREATE TABLE billing.event_h1 PARTITION OF billing.event
                FOR VALUES FROM ('2024-01-01') TO ('2024-07-01');
            CREATE TABLE billing.event_h2 PARTITION OF billing.event
                FOR VALUES FROM ('2024-07-01') TO ('2025-01-01');
            INSERT INTO hr.staff SELECT i, 1000 * i FROM generate_series(1, 5) i;
            INSERT INTO crm.customer
                SELECT i, 'name ' || i, i || '@example.org', lpad(i::text, 9, '0'), 'DE'
                FROM generate_series(1, 30) i;
            INSERT INTO billing.invoice
                SELECT i, 1 + i % 30, 1 + i % 5, 1.5 * i FROM generate_series(1, 90) i;
            INSERT INTO billing.event
                SELECT i, date '2024-01-01' + i, 1 + i % 90 FROM generate_series(1, 300) i;

            CREATE ROLE {ROLE} LOGIN PASSWORD 'clerk';
            GRANT USAGE ON SCHEMA crm, billing TO {ROLE};
            GRANT SELECT (id, name, country) ON crm.customer TO {ROLE};
            GRANT SELECT ON ALL TABLES IN SCHEMA billing TO {ROLE};
        """)
    yield postgres_url.replace("reader:reader", f"{ROLE}:clerk")
    with psycopg.connect(postgres_admin) as conn:
        conn.execute(f"DROP SCHEMA crm, billing, hr CASCADE; DROP ROLE {ROLE}")


@pytest.fixture
def clerk(clerk_url):
    db = connect(clerk_url)
    yield db
    db.close()


def test_only_what_the_role_can_read_is_listed_and_a_partitioned_table_once(clerk):
    # not hr.staff, not the tables in public, not event_h1 and event_h2
    assert [t["name"] for t in clerk.list_tables()] == [
        "billing.event", "billing.invoice", "crm.customer"]
    with pytest.raises(QueryError, match="no such table"):
        clerk.describe_table("hr.staff")


def test_the_description_says_which_columns_are_withheld(clerk, pg):
    info = clerk.describe_table("crm.customer")
    assert [c["name"] for c in info["columns"]] == ["id", "name", "email", "ssn", "country"]
    assert info["not_readable"] == ["email", "ssn"]
    # Only then. For a role that reads everything, like the benchmark's, nothing is new.
    assert "not_readable" not in clerk.describe_table("billing.invoice")
    assert "not_readable" not in pg.describe_table("album")


def test_a_sample_has_the_readable_columns(clerk):
    sample = clerk.sample_rows("crm.customer", 2)
    assert sample["columns"] == ["id", "name", "country"]
    assert len(sample["rows"]) == 2
    # it is the database that refuses the column, so another name for it doesn't help
    with pytest.raises(QueryError, match="permission denied"):
        clerk.run_select("SELECT email AS e FROM crm.customer")


def test_a_foreign_key_to_a_table_the_role_cannot_read_has_no_name(clerk):
    assert clerk.describe_table("billing.invoice")["foreign_keys"] == [
        {"columns": ["staff_id"], "ref_table": None, "ref_columns": ["id"]}]


def test_describe_on_the_command_line_says_both(clerk_url, capsys):
    main([clerk_url, "describe", "crm.customer"])
    assert "not readable by this role: email, ssn" in capsys.readouterr().out
    main([clerk_url, "describe", "billing.invoice"])
    assert "staff_id -> a table this role can't read (id)" in capsys.readouterr().out


def test_the_profiler_keeps_a_table_with_withheld_columns(clerk, capsys):
    # one query counts all columns of a table, and it used to fail on the first withheld one
    found = [(r["from"], r["to"]) for r in profile(clerk)["relationships"]]
    assert ("billing.invoice.customer_id", "crm.customer.id") in found
    assert capsys.readouterr().err == ""


def test_the_report_marks_a_withheld_column(clerk):
    text = render(run_profiler(clerk), clerk)
    assert "| `email` | text, not readable by this role |  |  |" in text
    assert "| `name` | text |  |  |" in text


def advisory_locks(postgres_admin):
    with psycopg.connect(postgres_admin) as conn:
        return conn.execute("""
            SELECT count(*) FROM pg_locks
            WHERE locktype = 'advisory'
              AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
        """).fetchone()[0]


def test_a_query_cannot_leave_an_advisory_lock_behind(pg, postgres_admin):
    # This kind of lock is taken with a SELECT and outlives the transaction. Another
    # program that waits for the same number would hang until this tool is closed.
    pg.run_select("SELECT pg_advisory_lock(424242)")
    assert advisory_locks(postgres_admin) == 0
    with pytest.raises(QueryError, match="division by zero"):
        pg.run_select("SELECT pg_advisory_lock(424242), 1 / (SELECT 0)")
    assert advisory_locks(postgres_admin) == 0


def test_a_role_that_can_do_too_much_gets_a_warning(clerk, pg, postgres_admin, sqlite_path):
    assert clerk.role_warning() is None
    # the benchmark's own role, as docker/init.sql makes it
    assert "pg_authid" in pg.role_warning()
    for target, said in [(postgres_admin, "superuser"), (sqlite_path, None)]:
        db = connect(target)
        assert said in db.role_warning() if said else db.role_warning() is None
        db.close()


def test_explore_prints_the_warning_and_tables_does_not(postgres_url, tmp_path, monkeypatch,
                                                         capsys):
    from schema_archaeology import llm

    done = [[("finish", {"summary": ""})]]
    monkeypatch.setattr(llm, "ClaudeLLM", lambda model, effort: llm.FakeLLM(done))
    main([postgres_url, "explore", "-o", str(tmp_path / "run")])
    assert "warning: this role can read pg_authid" in capsys.readouterr().err
    main([postgres_url, "tables"])
    assert capsys.readouterr().err == ""
