"""Download two real public databases and load them into data/ as SQLite files.

Nobody planted anything in these. Their owners documented which column refers
to which table, so the answers come from them and not from this repo.

ourairports  every airport, runway and radio frequency volunteers have entered
             at ourairports.com. Public domain. Six tables, 180,000 rows.
nycflights   every flight that left New York City in 2013. CC0. Five tables,
             370,000 rows.

Both are published as CSV files, which can't declare a foreign key. The id
columns the owners document as identifiers are declared as primary keys and
nothing else is. The downloads are pinned to one version and checked against a
hash, so everyone gets the same rows.

OurAirports also publishes user comments. They're left out because they hold
people's nicknames.

    python scripts/load_field.py --november    # OurAirports as it was a month earlier

That one goes in data/ourairports_nov.sqlite. Nothing is scored on it. It's there
to show what `schema-archaeology check` says when real data has moved on.
"""

import csv
import hashlib
import io
import re
import sqlite3
import sys
import tarfile
import zipfile
from pathlib import Path

from load_samples import fetch

DATA = Path(__file__).resolve().parent.parent / "data"

# the repo gets a new commit every day, this is the one from 2026-12-25
AIRPORTS_URL = "https://raw.githubusercontent.com/davidmegginson/ourairports-data"
AIRPORTS_COMMIT = "0923161ce2b82aa6eb3f6342c404ecd1ea5d0874"
AIRPORTS = {
    "airports": "6580b6598505f8965c96f48dd2409a5891d18250860ab2b519ca6466d7b2dc5b",
    "runways": "1c3d2d12f96784f2efd2b749d8134af9f2a4142c908f68bf28ccc9bb9a3e2e7f",
    "airport-frequencies": "66f166744a07e2e903f9eb3c9634e576a1c9dc730ab0b8b6c37b58a426d5c08e",
    "navaids": "d7292380662c33a95214945023ec0a5b13189599305fd18be739e167a97a9bd1",
    "countries": "2a9dbee691125b0cdb8ceb5fe227c48c903f99c488963b8e53e2ab366521c639",
    "regions": "bc2847233583793e987545674407e44bf898d7b1baaeea798cb07dd37da4a503",
}

# 2026-11-21. Navaids and countries haven't changed since
NOVEMBER_COMMIT = "e850302d9e66c2209edaa94a3b36bf8baf4312a1"
NOVEMBER = AIRPORTS | {
    "airports": "eeb71bb033c440c9f542837f374ec460abdca649fb473f6c61dc9814ddf32ddf",
    "runways": "9cb3b0b1f6793636626f6c3e293db14412bdc1667eec852df253bd71eb718893",
    "airport-frequencies": "910718536bbe60ec3ab300bed8208367d4e4165dd5ab0f606ede52b9a86be623",
    "regions": "9220d6582b804cfdec8432e5bb21456699c9df8969bf5d8886beb62ff0b1318b",
}

FLIGHTS_URL = ("https://files.pythonhosted.org/packages/a1/6a/"
               "ce6fe2de399a54e1fc4c4b60c61987854974b936bab6d0f6444bc76939db/"
               "nycflights13-0.0.3.tar.gz")
FLIGHTS_HASH = "d9ef2f5cf1bebca7e30b4daf69dcd7a8fd71f25b7196f5dc489879ad7e3e8a37"
FLIGHTS_KEYS = {"airports": "faa", "planes": "tailnum", "airlines": "carrier",
                "weather": None, "flights": None}


def download(url, sha256, dest):
    if not dest.exists():
        print(f"downloading {dest.name}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        fetch(url, dest)
    data = dest.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit(f"{dest} isn't the file this was written for, delete it and try again")
    return data


def column_type(values):
    """INTEGER, REAL or TEXT, whichever fits every value."""
    if values and all(re.fullmatch(r"-?(0|[1-9]\d*)", v) for v in values):
        return "INTEGER"
    # 007 is a code, not a number
    if values and all(re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?(e-?\d+)?", v, re.I) for v in values):
        return "REAL"
    return "TEXT"


def load_csv(conn, table, text, key, empty=("",)):
    """Create a table from the text of a CSV file. Values in empty become NULL."""
    head, *rows = csv.reader(io.StringIO(text, newline=""), skipinitialspace=True)
    rows = [[None if value in empty else value for value in row] for row in rows]
    columns = []
    for i, name in enumerate(head):
        type_ = column_type([row[i] for row in rows if row[i] is not None])
        columns.append(f'"{name}" {type_}' + (" PRIMARY KEY" if name == key else ""))
    conn.execute(f"CREATE TABLE {table} ({', '.join(columns)})")
    conn.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(head))})", rows)


def fresh(name):
    path = DATA / name
    path.unlink(missing_ok=True)
    print(f"creating {path.name}")
    return sqlite3.connect(path)


def load_airports(commit=AIRPORTS_COMMIT, hashes=AIRPORTS, name="ourairports", folder="field"):
    files = {table: download(f"{AIRPORTS_URL}/{commit}/{table}.csv", sha256,
                             DATA / folder / f"{table}.csv")
             for table, sha256 in hashes.items()}
    with fresh(f"{name}.sqlite") as conn:
        for table, data in files.items():
            load_csv(conn, table.replace("-", "_"), data.decode("utf-8"), "id")
    conn.close()


def load_flights():
    archive = download(FLIGHTS_URL, FLIGHTS_HASH, DATA / "field" / "nycflights13.tar.gz")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar, fresh("nycflights.sqlite") as conn:
        for table, key in FLIGHTS_KEYS.items():
            path = f"nycflights13-0.0.3/nycflights13/data/{table}.csv"
            if table == "flights":  # the big one is zipped inside the archive
                with zipfile.ZipFile(tar.extractfile(path + ".zip")) as inner:
                    data = inner.read("flights.csv")
            else:
                data = tar.extractfile(path).read()
            load_csv(conn, table, data.decode("utf-8"), key, empty=("", "NA"))
    conn.close()


if __name__ == "__main__":
    if "--november" in sys.argv:
        load_airports(NOVEMBER_COMMIT, NOVEMBER, "ourairports_nov", "field_nov")
    else:
        load_airports()
        load_flights()
