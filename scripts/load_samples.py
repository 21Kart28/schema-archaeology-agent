"""Download Chinook and Sakila and load them into the docker postgres.

Run `docker compose up -d --wait` first, then `python scripts/load_samples.py`.
Downloads go in data/ (gitignored) and are skipped if already there.
"""

import subprocess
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


def download():
    DATA.mkdir(exist_ok=True)
    for name, url in FILES.items():
        dest = DATA / name
        if dest.exists():
            continue
        print(f"downloading {name}")
        urllib.request.urlretrieve(url, dest)


def psql(db, sql_file=None, command=None):
    cmd = ["docker", "compose", "exec", "-T", "db",
           "psql", "-q", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", db]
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

    print("done")


if __name__ == "__main__":
    main()
