"""Download Chinook and Sakila and load them into the docker postgres.

Run `docker compose up -d --wait` first, then `python scripts/load_samples.py`.
Downloads go in data/ (gitignored) and are skipped if already there.

If PGHOST is set, psql is run directly against that server instead of inside
the docker container (PGUSER and PGPASSWORD say who to log in as). CI uses this.
"""

import os
import subprocess
import time
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

CHINOOK = "https://raw.githubusercontent.com/lerocha/chinook-database/master/ChinookDatabase/DataSources"
SAKILA = "https://raw.githubusercontent.com/jOOQ/sakila/main/postgres-sakila-db"

FILES = {
    "chinook.sql": f"{CHINOOK}/Chinook_PostgreSql.sql",
    "chinook.sqlite": f"{CHINOOK}/Chinook_Sqlite.sqlite",
    "sakila-schema.sql": f"{SAKILA}/postgres-sakila-schema.sql",
    "sakila-data.sql": f"{SAKILA}/postgres-sakila-insert-data.sql",
}


def fetch(url, dest):
    """Download a file, trying again when the server is busy (503 and friends)."""
    for wait in (5, 20, None):
        try:
            return urllib.request.urlretrieve(url, dest)
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def download():
    DATA.mkdir(exist_ok=True)
    for name, url in FILES.items():
        dest = DATA / name
        if dest.exists():
            continue
        print(f"downloading {name}")
        fetch(url, dest)


def psql(db, sql_file=None, command=None):
    cmd = ["psql", "-q", "-v", "ON_ERROR_STOP=1", "-d", db]
    if "PGHOST" not in os.environ:
        cmd = ["docker", "compose", "exec", "-T", "db"] + cmd + ["-U", "postgres"]
    if command:
        subprocess.run(cmd + ["-c", command], check=True)
    else:
        with open(sql_file, "rb") as f:
            subprocess.run(cmd, stdin=f, stdout=subprocess.DEVNULL, check=True)


def main():
    download()

    # the chinook script drops/creates its own database and connects to it
    print("loading chinook")
    psql("postgres", sql_file=DATA / "chinook.sql")

    print("loading sakila")
    psql("postgres", command="DROP DATABASE IF EXISTS sakila")
    psql("postgres", command="CREATE DATABASE sakila")
    psql("sakila", sql_file=DATA / "sakila-schema.sql")
    psql("sakila", sql_file=DATA / "sakila-data.sql")
    # sakila's script lets every role create tables, and reader must not
    psql("sakila", command="REVOKE CREATE ON SCHEMA public FROM PUBLIC")

    print("done")


if __name__ == "__main__":
    main()
