"""Make copies of the seeded databases with meaningless names.

Creates chinook_obf and sakila_obf from chinook_seeded and sakila_seeded.
Every table becomes t_01, t_02... and every column c_001, c_002..., in a
shuffled order. Views, functions, sequences and custom types are gone. The
rows are the same.

Why: Chinook and Sakila are in every model's training data, and names like
album.artist_id give the relationships away without looking at any data. On
these copies a system has to work from the values.

The answer key goes in ground_truth/<name>_obf.json: the same relationships
under their new names, and for each issue the keys of the bad rows (renaming
doesn't change the rows, so they're read from the seeded database).

Run seed_issues.py first.
"""

import json
import os
import random
import re
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from load_samples import psql  # noqa: E402
from schema_archaeology.score import all_rows, load_truth  # noqa: E402
from schema_archaeology.db import connect  # noqa: E402
from schema_archaeology.verify import key  # noqa: E402

SEED = 2027  # same seed, same names, so the committed answer key stays valid
HOST = os.environ.get("PGHOST", "localhost")
PORT = os.environ.get("POSTGRES_PORT", os.environ.get("PGPORT", "5432"))
PASSWORD = os.environ.get("POSTGRES_PASSWORD", "postgres")

TABLES = """
    SELECT c.oid, c.relname FROM pg_class c
    WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r'
      AND c.oid NOT IN (SELECT inhrelid FROM pg_inherits)  -- sakila's empty partitions
    ORDER BY c.relname
"""
# typtype e and d are enums and domains (mpaa_rating, year), stored as text in
# the copy. The tsvector column is a search index over the title, not data.
COLUMNS = """
    SELECT a.attname, t.typtype IN ('e', 'd') AS custom
    FROM pg_attribute a JOIN pg_type t ON t.oid = a.atttypid
    WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
      AND t.typname != 'tsvector'
    ORDER BY a.attnum
"""
PRIMARY_KEY = """
    SELECT a.attname FROM pg_constraint con
    CROSS JOIN unnest(con.conkey) WITH ORDINALITY k(num, pos)
    JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.num
    WHERE con.conrelid = %s AND con.contype = 'p' ORDER BY k.pos
"""


def numbered(prefix, names, rng):
    """Give each name a number in random order: {"album": "t_07", ...}."""
    shuffled = list(names)
    rng.shuffle(shuffled)
    return {name: f"{prefix}_{i:0{WIDTH[prefix]}d}" for i, name in enumerate(shuffled, 1)}


WIDTH = {"t": 2, "c": 3}


def obfuscate(base):
    source, target = f"{base}_seeded", f"{base}_obf"
    print(f"creating {target}")
    psql("postgres", command=f"DROP DATABASE IF EXISTS {target} WITH (FORCE)")
    psql("postgres", command=f"CREATE DATABASE {target} TEMPLATE {source}")

    rng = random.Random(SEED)
    columns = {}  # "album.artist_id" -> "t_07.c_02"
    url = f"postgresql://postgres:{PASSWORD}@{HOST}:{PORT}/{target}"
    with psycopg.connect(url) as conn:
        tables = conn.execute(TABLES).fetchall()
        table_names = numbered("t", [name for _, name in tables], rng)
        conn.execute("CREATE SCHEMA obf")
        table_cols = {table: conn.execute(COLUMNS, (oid,)).fetchall() for oid, table in tables}
        # Columns are numbered across the whole database, so no two tables
        # share a column name. Two columns both called c_04 would look related.
        every = [(table, name) for table, cols in table_cols.items() for name, _ in cols]
        numbers = numbered("c", every, rng)
        for oid, table in tables:
            cols = table_cols[table]
            col_names = {name: numbers[table, name] for name, _ in cols}
            new = table_names[table]
            # new column order too, so position gives nothing away
            select = ", ".join(
                f'"{name}"{"::text" if custom else ""} AS {col_names[name]}'
                for name, custom in sorted(cols, key=lambda c: col_names[c[0]])
            )
            conn.execute(f'CREATE TABLE obf.{new} AS SELECT {select} FROM public."{table}"')
            pk = [col_names[name] for (name,) in conn.execute(PRIMARY_KEY, (oid,))]
            if pk:
                conn.execute(f"ALTER TABLE obf.{new} ADD PRIMARY KEY ({', '.join(pk)})")
            for name, _ in cols:
                columns[f"{table}.{name}"] = f"{new}.{col_names[name]}"
        # everything that still carries an old name goes with the old schema
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("ALTER SCHEMA obf RENAME TO public")

    truth = load_truth(source)
    db = connect(f"postgresql://reader:reader@{HOST}:{PORT}/{source}")

    def rows_of(item):
        return sorted((list(key(row)) for row in all_rows(db, item["query"])), key=repr)

    answer = {
        "source": source,
        "relationships": [
            {**rel, "from": columns[rel["from"]], "to": columns[rel["to"]]}
            for rel in truth["relationships"]
        ],
        "issues": [
            {"id": i["id"], "kind": i["kind"], "table": table_names[i["table"]],
             "description": i["description"], "keys": rows_of(i)}
            for i in truth["issues"] if "only_in" not in i
        ],
        "allowed": [
            {"table": table_names[a["table"]], "description": a["description"],
             "keys": rows_of(a)}
            for a in truth["allowed"] if "only_in" not in a
        ],
        "names": {"tables": table_names, "columns": columns},
    }
    db.close()
    path = ROOT / "ground_truth" / f"{target}.json"
    # one line per list of row keys, some have thousands
    text = re.sub(r"\[\s+([^\[\]{}]+?)\s+\]", r"[\1]", json.dumps(answer, indent=1))
    text = re.sub(r"\[\s+(\[[^{}]+?\])\s+\]", lambda m: "[" + " ".join(m[1].split()) + "]", text)
    path.write_text(text + "\n", "utf-8")
    print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    obfuscate("chinook")
    obfuscate("sakila")
