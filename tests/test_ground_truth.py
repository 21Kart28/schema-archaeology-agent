import tomllib
from pathlib import Path

import psycopg
import pytest

from schema_archaeology.db import connect

from conftest import PG_SERVER

ROOT = Path(__file__).parent.parent
TRUTH = tomllib.loads((ROOT / "ground_truth" / "chinook.toml").read_text("utf-8"))


@pytest.fixture(scope="module")
def chinook():
    try:
        db = connect(f"postgresql://reader:reader@{PG_SERVER}/chinook")
    except psycopg.OperationalError:
        pytest.skip("chinook isn't loaded")
    yield db
    db.close()


@pytest.fixture(scope="module")
def chinook_sqlite():
    path = ROOT / "data" / "chinook.sqlite"
    if not path.exists():
        pytest.skip("chinook isn't downloaded")
    db = connect(str(path))
    yield db
    db.close()


def count(db, query):
    return db.run_select(f"SELECT count(*) FROM ({query}) q")["rows"][0][0]


@pytest.mark.parametrize("rel", TRUTH["relationships"], ids=lambda r: r["from"])
def test_relationship_holds(chinook, rel):
    table, col = rel["from"].split(".")
    ref_table, ref_col = rel["to"].split(".")
    assert count(chinook, f"SELECT {col} FROM {table} WHERE {col} IS NOT NULL") > 0
    orphans = f"""
        SELECT 1 FROM {table} a
        WHERE {col} IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM {ref_table} b WHERE b.{ref_col} = a.{col})
    """
    assert count(chinook, orphans) == 0
    assert chinook.describe_table(ref_table)["primary_key"] == [ref_col]


def test_no_declared_foreign_key_is_missing(chinook):
    declared = {
        (f"{t['name']}.{fk['columns'][0]}", f"{fk['ref_table']}.{fk['ref_columns'][0]}")
        for t in chinook.list_tables()
        for fk in chinook.describe_table(t["name"])["foreign_keys"]
    }
    listed = [(rel["from"], rel["to"]) for rel in TRUTH["relationships"]]
    assert sorted(listed) == sorted(declared)


@pytest.mark.parametrize("issue", TRUTH["issues"], ids=lambda i: i["id"])
def test_issue_exists(request, issue):
    sqlite = issue.get("only_in") == "sqlite"
    db = request.getfixturevalue("chinook_sqlite" if sqlite else "chinook")
    assert count(db, issue["query"]) == issue["rows"]
