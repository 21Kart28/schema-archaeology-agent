"""Read-only database access for the agent's tools.

Both classes return the same shapes, so callers don't need to know which
database they're talking to.
"""

import sqlite3
from pathlib import Path

import psycopg


class QueryError(Exception):
    pass


def connect(target):
    """Open a postgres URL or a path to a SQLite file."""
    if target.startswith(("postgresql://", "postgres://")):
        return PostgresDB(target)
    return SQLiteDB(target)


class SQLiteDB:
    def __init__(self, path):
        path = Path(path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"no such database: {path}")
        self.conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)

    def close(self):
        self.conn.close()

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
"""


class PostgresDB:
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
        columns = self.conn.execute(
            """
            SELECT attname, format_type(atttypid, atttypmod), NOT attnotnull
            FROM pg_attribute
            WHERE attrelid = %s AND attnum > 0 AND NOT attisdropped
            ORDER BY attnum
            """,
            (oid,),
        )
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
        return {
            "name": table,
            "columns": [
                {"name": name, "type": type_, "nullable": nullable}
                for name, type_, nullable in columns
            ],
            "primary_key": next((cols for kind, _, cols, _ in keys if kind == "p"), []),
            "foreign_keys": sorted(fks, key=lambda fk: fk["columns"]),
        }

    def _table_oid(self, table):
        row = self.conn.execute(
            f"SELECT oid FROM ({PG_TABLES}) t WHERE name = %s", (table,)
        ).fetchone()
        if row is None:
            raise QueryError(f"no such table: {table}")
        return row[0]
