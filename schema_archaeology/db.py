"""Read-only database access for the agent's tools.

Both classes return the same shapes, so callers don't need to know which
database they're talking to.
"""

import re
import sqlite3
import time
from pathlib import Path
from typing import Protocol

import psycopg

MAX_ROWS = 100
TIMEOUT = 5  # seconds
MAX_VALUE = 1_000_000  # bytes in one SQLite value


class QueryError(Exception):
    pass


class QueryTimeout(QueryError):
    """The time limit cut the query off. That says nothing about the data."""


def check_select(query):
    """Reject anything that obviously isn't a query, with a readable error.

    This isn't what keeps the database safe. A WITH can hide a DELETE and a
    SELECT can call a function that writes, so the connections are read-only.
    """
    start = re.sub(r"\A(\s|--[^\n]*(\n|\Z)|/\*.*?\*/)+", "", query, flags=re.DOTALL)
    if not re.match(r"(select|with)\b", start, re.IGNORECASE):
        raise QueryError("only SELECT queries are allowed")


def quote(table):
    return '"' + table.replace('"', '""') + '"'


def fetch(cursor, limit, cap):
    limit = max(1, min(limit, cap))
    rows = cursor.fetchmany(limit + 1)
    return {
        "columns": [col[0] for col in cursor.description],
        "rows": rows[:limit],
        "truncated": len(rows) > limit,
    }


class Database(Protocol):
    """What the rest of the code asks of a database. SQLiteDB and PostgresDB both fit.

    Tables come as {"name", "type"}, a description as {"name", "columns", "primary_key",
    "foreign_keys"}, rows as {"columns", "rows", "truncated"}.
    """

    timeout: float  # seconds one query may take

    def list_tables(self) -> list[dict]: ...
    def describe_table(self, table: str) -> dict: ...
    def sample_rows(self, table: str, limit: int = 5) -> dict: ...
    def run_select(self, query: str, limit: int = MAX_ROWS, cap: int = MAX_ROWS) -> dict: ...
    def role_warning(self) -> str | None: ...
    def close(self) -> None: ...


def connect(target: str) -> Database:
    """Open a postgres URL or a path to a SQLite file."""
    if target.startswith(("postgresql://", "postgres://")):
        return PostgresDB(target)
    return SQLiteDB(target)


class SQLiteDB:
    timeout: float = TIMEOUT

    def __init__(self, path):
        path = Path(path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"no such database: {path}")
        self.conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        # The timeout is only checked between steps of a query, so one function
        # call on a huge string can outlast it, and zeroblob(1e9) fills the memory
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_VALUE)
        # Old files hold text in other encodings. Without this, one such value
        # makes every query that touches it fail
        self.conn.text_factory = lambda raw: raw.decode("utf-8", "replace")

    def close(self):
        self.conn.close()

    def role_warning(self):
        return None  # a file has no roles. See PostgresDB

    def list_tables(self):
        rows = self.conn.execute(
            """
            SELECT name, type FROM sqlite_master
            WHERE type IN ('table', 'view') AND substr(name, 1, 7) != 'sqlite_'
            ORDER BY name
            """
        )
        return [{"name": name, "type": kind} for name, kind in rows]

    def describe_table(self, table):
        self._check_table(table)
        info = self.conn.execute(
            'SELECT name, type, "notnull", pk FROM pragma_table_info(?) ORDER BY cid',
            (table,),
        ).fetchall()
        return {
            "name": table,
            "columns": [
                {"name": name, "type": type_, "nullable": not notnull and not pk}
                for name, type_, notnull, pk in info
            ],
            "primary_key": self._primary_key(table),
            "foreign_keys": self._foreign_keys(table),
        }

    def sample_rows(self, table, limit=5):
        self._check_table(table)
        return self.run_select(f"SELECT * FROM {quote(table)}", limit)

    def run_select(self, query, limit=MAX_ROWS, cap=MAX_ROWS):
        check_select(query)
        deadline = time.monotonic() + self.timeout
        self.conn.set_authorizer(self._authorize)
        self.conn.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
        try:
            return fetch(self.conn.execute(query), limit, cap)
        except (sqlite3.Error, sqlite3.Warning) as e:
            if time.monotonic() > deadline:
                raise QueryTimeout(f"query took longer than {self.timeout}s") from e
            if str(e) == "interrupted":
                # Not by the deadline, so by Ctrl-C: it arrived while SQLite was asking the
                # handler above, and SQLite made a failed query of it. The run would go on.
                raise KeyboardInterrupt from e
            raise QueryError(str(e)) from e
        finally:
            self.conn.set_authorizer(None)
            self.conn.set_progress_handler(None, 0)

    @staticmethod
    def _authorize(action, *args):
        # mode=ro still lets ATTACH create new files
        allowed = (
            sqlite3.SQLITE_SELECT,
            sqlite3.SQLITE_READ,
            sqlite3.SQLITE_FUNCTION,
            sqlite3.SQLITE_RECURSIVE,
        )
        return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY

    def _check_table(self, table):
        if table not in [t["name"] for t in self.list_tables()]:
            raise QueryError(f"no such table: {table}")

    def _primary_key(self, table):
        rows = self.conn.execute(
            "SELECT name FROM pragma_table_info(?) WHERE pk > 0 ORDER BY pk", (table,)
        )
        return [name for (name,) in rows]

    def _foreign_keys(self, table):
        rows = self.conn.execute(
            'SELECT id, "table", "from", "to" FROM pragma_foreign_key_list(?) ORDER BY id, seq',
            (table,),
        )
        fks = {}
        for id_, ref_table, col, ref_col in rows:
            fk = fks.setdefault(
                id_, {"columns": [], "ref_table": ref_table, "ref_columns": []}
            )
            fk["columns"].append(col)
            if ref_col is not None:
                fk["ref_columns"].append(ref_col)
        for fk in fks.values():
            # "REFERENCES artist" with no column means artist's primary key
            if not fk["ref_columns"]:
                fk["ref_columns"] = self._primary_key(fk["ref_table"])
        return sorted(fks.values(), key=lambda fk: fk["columns"])


# Tables in public go by their plain name, anything else is schema.table.
PG_TABLES = """
    SELECT c.oid,
           CASE n.nspname WHEN 'public' THEN '' ELSE n.nspname || '.' END || c.relname AS name,
           CASE WHEN c.relkind IN ('v', 'm') THEN 'view' ELSE 'table' END AS type
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'f', 'v', 'm')
      AND n.nspname !~ '^pg_' AND n.nspname != 'information_schema'
      -- a partitioned table once, not once more for each of its parts
      AND NOT c.relispartition
      -- only what this role can read. A grant on some columns is enough
      AND has_schema_privilege(n.oid, 'USAGE') AND has_any_column_privilege(c.oid, 'SELECT')
"""


class PostgresDB:
    timeout: float = TIMEOUT

    def __init__(self, url):
        self.conn = psycopg.connect(url, autocommit=True)
        self.conn.read_only = True

    def close(self):
        self.conn.close()

    def list_tables(self):
        rows = self.conn.execute(f"SELECT name, type FROM ({PG_TABLES}) t ORDER BY name")
        return [{"name": name, "type": kind} for name, kind in rows]

    def describe_table(self, table):
        oid = self._table_oid(table)
        columns = self._columns(oid)
        # information_schema hides constraints from users who only have SELECT
        keys = self.conn.execute(
            f"""
            SELECT con.contype::text, ref.name,
                   ARRAY(SELECT attname::text
                         FROM unnest(con.conkey) WITH ORDINALITY k(num, pos)
                         JOIN pg_attribute ON attrelid = con.conrelid AND attnum = k.num
                         ORDER BY pos),
                   ARRAY(SELECT attname::text
                         FROM unnest(con.confkey) WITH ORDINALITY k(num, pos)
                         JOIN pg_attribute ON attrelid = con.confrelid AND attnum = k.num
                         ORDER BY pos)
            FROM pg_constraint con
            LEFT JOIN ({PG_TABLES}) ref ON ref.oid = con.confrelid
            WHERE con.conrelid = %s AND con.contype IN ('p', 'f')
            """,
            (oid,),
        ).fetchall()
        fks = [
            {"columns": cols, "ref_table": ref_table, "ref_columns": ref_cols}
            for kind, ref_table, cols, ref_cols in keys
            if kind == "f"
        ]
        info = {
            "name": table,
            "columns": [
                {"name": name, "type": type_, "nullable": nullable}
                for name, type_, nullable, _ in columns
            ],
            "primary_key": next((cols for kind, _, cols, _ in keys if kind == "p"), []),
            "foreign_keys": sorted(fks, key=lambda fk: fk["columns"]),
        }
        # The catalog shows every column's name and type to anyone. Whether the role may
        # read the values is another matter, and only then is this key there.
        withheld = [name for name, _, _, readable in columns if not readable]
        if withheld:
            info["not_readable"] = withheld
        return info

    def sample_rows(self, table, limit=5):
        oid = self._table_oid(table)
        name = self.conn.execute(
            """
            SELECT format('%%I.%%I', nspname, relname)
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.oid = %s
            """,
            (oid,),
        ).fetchone()[0]
        # not SELECT *, which the database refuses when one column is withheld from the role
        readable = [quote(column) for column, _, _, ok in self._columns(oid) if ok]
        return self.run_select(f"SELECT {', '.join(readable)} FROM {name}", limit)

    def run_select(self, query, limit=MAX_ROWS, cap=MAX_ROWS):
        check_select(query)
        try:
            try:
                with self.conn.transaction(force_rollback=True):
                    self.conn.execute(
                        "SELECT set_config('statement_timeout', %s, true)", (f"{self.timeout}s",)
                    )
                    # a named cursor only accepts a single query and doesn't pull
                    # the whole result into memory
                    with self.conn.cursor(name="run_select") as cur:
                        cur.execute(query)
                        return fetch(cur, limit, cap)
            finally:
                # A lock taken with pg_advisory_lock() outlives the rollback, and a
                # program that uses the same number would wait for it. Inside the
                # outer try, so that a failure here is reported like any other.
                self.conn.execute("SELECT pg_advisory_unlock_all()")
        except psycopg.errors.QueryCanceled as e:
            raise QueryTimeout(f"query took longer than {self.timeout}s") from e
        except psycopg.Error as e:
            raise QueryError(str(e)) from e

    def role_warning(self):
        """One sentence if this role can do more than this tool should be given, else None.

        The tool only sends SELECTs in read-only transactions. But what a SELECT
        may read and call is up to the role, and the rows go to the model.
        """
        superuser, hashes = self.conn.execute(
            "SELECT current_setting('is_superuser') = 'on', "
            "has_table_privilege('pg_catalog.pg_authid', 'SELECT')"
        ).fetchone()
        if superuser:
            return ("this role is a superuser. A query can read files on the server and "
                    "end other sessions")
        if hashes:
            return ("this role can read pg_authid, which holds the password hashes of all "
                    "roles. Members of pg_read_all_data can")
        return None

    def _columns(self, oid):
        """A table's columns as (name, type, nullable, may this role read it)."""
        return self.conn.execute(
            """
            SELECT attname, format_type(atttypid, atttypmod), NOT attnotnull,
                   has_column_privilege(attrelid, attnum, 'SELECT')
            FROM pg_attribute
            WHERE attrelid = %s AND attnum > 0 AND NOT attisdropped
            ORDER BY attnum
            """,
            (oid,),
        ).fetchall()

    def _table_oid(self, table):
        row = self.conn.execute(
            f"SELECT oid FROM ({PG_TABLES}) t WHERE name = %s", (table,)
        ).fetchone()
        if row is None:
            raise QueryError(f"no such table: {table}")
        return row[0]
