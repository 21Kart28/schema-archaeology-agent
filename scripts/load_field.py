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
"""

import csv
import hashlib
import io
import re
import sqlite3
import tarfile
import urllib.request
import zipfile
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# the repo gets a new commit every day, this is the one from 2026-12-25
AIRPORTS_URL = ("https://raw.githubusercontent.com/davidmegginson/ourairports-data/"
                "0923161ce2b82aa6eb3f6342c404ecd1ea5d0874")
AIRPORTS = {
    "airports": "6580b6598505f8965c96f48dd2409a5891d18250860ab2b519ca6466d7b2dc5b",
    "runways": "1c3d2d12f96784f2efd2b749d8134af9f2a4142c908f68bf28ccc9bb9a3e2e7f",
    "airport-frequencies": "66f166744a07e2e903f9eb3c9634e576a1c9dc730ab0b8b6c37b58a426d5c08e",
    "navaids": "d7292380662c33a95214945023ec0a5b13189599305fd18be739e167a97a9bd1",
    "countries": "2a9dbee691125b0cdb8ceb5fe227c48c903f99c488963b8e53e2ab366521c639",
    "regions": "bc2847233583793e987545674407e44bf898d7b1baaeea798cb07dd37da4a503",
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
        urllib.request.urlretrieve(url, dest)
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


def load_airports():
    files = {name: download(f"{AIRPORTS_URL}/{name}.csv", sha256, DATA / "field" / f"{name}.csv")
             for name, sha256 in AIRPORTS.items()}
    with fresh("ourairports.sqlite") as conn:
        for name, data in files.items():
            load_csv(conn, name.replace("-", "_"), data.decode("utf-8"), "id")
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
    load_airports()
    load_flights()
