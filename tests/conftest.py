import os
import sqlite3

import psycopg
import pytest

from schema_archaeology.db import connect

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
    server.execute("DROP DATABASE IF EXISTS archaeology_test")
    server.execute("CREATE DATABASE archaeology_test")
    with psycopg.connect(f"{admin}/archaeology_test") as conn:
        conn.execute(SCHEMA)
        conn.execute("CREATE SCHEMA sales")
        conn.execute("CREATE TABLE sales.orders (artist_id INTEGER REFERENCES artist)")
    yield f"postgresql://reader:reader@{PG_SERVER}/archaeology_test"
    server.execute("DROP DATABASE archaeology_test WITH (FORCE)")
    server.close()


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
