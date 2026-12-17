"""Make copies of the sample databases with known problems planted in them.

Creates chinook_seeded and sakila_seeded. The copies have no declared foreign
keys, so relationships have to be worked out from the data. Run load_samples.py
first. Running this again starts over from a clean copy.
"""

import tomllib
from pathlib import Path

from load_samples import psql

GROUND_TRUTH = Path(__file__).resolve().parent.parent / "ground_truth"

DROP_FOREIGN_KEYS = """
DO $$
DECLARE fk record;
BEGIN
    FOR fk IN SELECT conrelid::regclass AS tbl, conname FROM pg_constraint
              WHERE contype = 'f' AND connamespace = 'public'::regnamespace
    LOOP
        EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', fk.tbl, fk.conname);
    END LOOP;
END $$
"""

# sakila's triggers would stamp last_update on every row we touch, which gives
# the planted problems away
NO_TRIGGERS = "SET session_replication_role = replica"


def seed(source):
    target = f"{source}_seeded"
    print(f"creating {target}")
    truth = tomllib.loads((GROUND_TRUTH / f"{target}.toml").read_text("utf-8"))
    psql("postgres", command=f"DROP DATABASE IF EXISTS {target} WITH (FORCE)")
    psql("postgres", command=f"CREATE DATABASE {target} TEMPLATE {source}")
    statements = [DROP_FOREIGN_KEYS, NO_TRIGGERS] + [i["seed"] for i in truth["issues"]]
    psql(target, command=";\n".join(statements))


if __name__ == "__main__":
    seed("chinook")
    seed("sakila")
