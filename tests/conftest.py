import os
import sqlite3
import sys
from pathlib import Path

import psycopg
import pytest

from schema_archaeology.db import connect

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

PG_SERVER = os.environ.get("TEST_PG_SERVER", "localhost:5432")
PG_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "postgres")

SCHEMA = """
CREATE TABLE artist (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE album (
    id INTEGER PRIMARY KEY,
    title TEXT,
    artist_id INTEGER NOT NULL REFERENCES artist
);
CREATE TABLE track (
    album_id INTEGER REFERENCES album (id),
    position INTEGER,
    title TEXT,
    PRIMARY KEY (album_id, position)
);
CREATE TABLE play (
    id INTEGER PRIMARY KEY,
    track_position INTEGER,
    track_album INTEGER,
    FOREIGN KEY (track_album, track_position) REFERENCES track (album_id, position)
);
CREATE TABLE "Odd ""Name" (id INTEGER PRIMARY KEY);
CREATE VIEW album_names AS SELECT title FROM album;
INSERT INTO artist VALUES (1, 'Nina Simone'), (2, 'Can'), (3, 'Low');
INSERT INTO album VALUES (1, 'Pastel Blues', 1), (2, 'Tago Mago', 2);
"""


@pytest.fixture(scope="session")
def sqlite_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "test.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.close()
    return str(path)


@pytest.fixture(scope="session")
def postgres_url():
    admin = f"postgresql://postgres:{PG_PASSWORD}@{PG_SERVER}"
    try:
        server = psycopg.connect(f"{admin}/postgres", autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("postgres isn't running")
    # one per process, so two test runs on the same server don't drop each other's
    name = f"archaeology_test_{os.getpid()}"
    server.execute(f"DROP DATABASE IF EXISTS {name}")
    server.execute(f"CREATE DATABASE {name}")
    with psycopg.connect(f"{admin}/{name}") as conn:
        conn.execute(SCHEMA)
        conn.execute("CREATE SCHEMA sales")
        conn.execute("CREATE TABLE sales.orders (artist_id INTEGER REFERENCES artist)")
    yield f"postgresql://reader:reader@{PG_SERVER}/{name}"
    server.execute(f"DROP DATABASE {name} WITH (FORCE)")
    server.close()


@pytest.fixture(scope="session")
def postgres_admin(postgres_url):
    """The same test database as its owner, for tests that make their own tables or roles."""
    return postgres_url.replace("reader:reader", f"postgres:{PG_PASSWORD}")


@pytest.fixture(params=["sqlite_path", "postgres_url"])
def db(request):
    db = connect(request.getfixturevalue(request.param))
    yield db
    db.close()


@pytest.fixture
def pg(postgres_url):
    db = connect(postgres_url)
    yield db
    db.close()


@pytest.fixture(scope="session")
def heldout_path(tmp_path_factory):
    """The held-out database, built fresh. No server or download needed."""
    import make_heldout

    return str(make_heldout.main(tmp_path_factory.mktemp("heldout") / "heldout.sqlite"))


@pytest.fixture
def heldout(heldout_path):
    db = connect(heldout_path)
    yield db
    db.close()


@pytest.fixture(scope="session")
def merged_path(tmp_path_factory):
    """The hard database, built fresh."""
    import make_merged

    return str(make_merged.main(tmp_path_factory.mktemp("merged") / "merged.sqlite"))


@pytest.fixture
def merged(merged_path):
    db = connect(merged_path)
    yield db
    db.close()


@pytest.fixture(scope="session")
def fresh_path(tmp_path_factory):
    """The town's back office, built fresh."""
    import make_fresh

    return str(make_fresh.main(tmp_path_factory.mktemp("fresh") / "fresh.sqlite"))


@pytest.fixture
def fresh(fresh_path):
    db = connect(fresh_path)
    yield db
    db.close()


@pytest.fixture
def shop(tmp_path):
    """A tiny shop with one of everything the verifier has to say no to."""
    path = tmp_path / "shop.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE customer (id INTEGER PRIMARY KEY, name TEXT, city TEXT, ref INTEGER);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, broken_id INTEGER,
                             empty_id INTEGER, total NUMERIC, note TEXT);
        CREATE TABLE line (order_id INTEGER, pos INTEGER, qty INTEGER,
                           PRIMARY KEY (order_id, pos));
        CREATE TABLE log (msg TEXT);
        INSERT INTO customer VALUES (1, 'Ana', 'Lima', 1), (2, 'Bo', 'Lima', 1),
                                    (3, 'Cy', 'Oslo', 2), (4, 'Di', 'Oslo', 2), (5, 'Ed', 'Rome', 3);
        INSERT INTO log VALUES ('started');
        """
    )
    for i in range(1, 41):
        # customer_id: 1 of 40 points nowhere. broken_id: 16 of 40 do.
        customer = 99 if i == 40 else 1 + i % 5
        broken = 50 + i if i <= 16 else 1 + i % 5
        conn.execute("INSERT INTO orders VALUES (?, ?, ?, NULL, ?, 'x')",
                     (i, customer, broken, -5 if i == 7 else 10 * i))
        conn.execute("INSERT INTO line VALUES (?, 1, 2), (?, 2, 1)", (i, i))
    conn.commit()
    conn.close()
    db = connect(str(path))
    yield db
    db.close()
