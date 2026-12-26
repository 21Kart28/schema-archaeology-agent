"""Download Chinook and Sakila and load them into the docker postgres.

Run `docker compose up -d --wait` first, then `python scripts/load_samples.py`.
Downloads go in data/ (gitignored) and are skipped if already there. A file
that isn't the version the answer keys were written for stops the script.

If PGHOST is set, psql is run directly against that server instead of inside
the docker container (PGUSER and PGPASSWORD say who to log in as). CI uses this.
"""

import hashlib
import os
import subprocess
import time
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# Both projects still change, and a new row there would change every score here. So
# the addresses name the commit the answer keys were written for (the newest on
# 2026-12-26), and each file is checked against its hash.
CHINOOK = ("https://raw.githubusercontent.com/lerocha/chinook-database/"
           "7f67772503d71ba90f19283c38e93923addb43fa/ChinookDatabase/DataSources")
SAKILA = ("https://raw.githubusercontent.com/jOOQ/sakila/"
          "e089a5b1ec9af0df7a9c6a5d47d49fa1736a4e84/postgres-sakila-db")

FILES = {
    "chinook.sql": (f"{CHINOOK}/Chinook_PostgreSql.sql",
                    "e3fde5c1a5b51a2a91429a702c9ca6e69ba56e6c7f5e112724d70c3d03db695e"),
    "chinook.sqlite": (f"{CHINOOK}/Chinook_Sqlite.sqlite",
                       "7651ba378ac2fcd0dfc3c66fb101f7a7eed3ba39a612ec642b96e20702061f15"),
    "sakila-schema.sql": (f"{SAKILA}/postgres-sakila-schema.sql",
                          "eaa8cfc2fd358e70617d31ed3638196982944749929f02e90b980457855bfa48"),
    "sakila-data.sql": (f"{SAKILA}/postgres-sakila-insert-data.sql",
                        "5abfb27721f56443dcd67b0fe4313c66c2ceca5e552fc1e31b2fb289157ff2e9"),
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


def download(url, sha256, dest):
    """Fetch a file unless it's there, and make sure it's the version we expect."""
    if not dest.exists():
        print(f"downloading {dest.name}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        fetch(url, dest)
    data = dest.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit(f"{dest} isn't the file this was written for, delete it and try again")
    return data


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
    for name, (url, sha256) in FILES.items():
        download(url, sha256, DATA / name)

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
