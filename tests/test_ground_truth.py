import tomllib
from pathlib import Path

import psycopg
import pytest

from schema_archaeology.db import connect

from conftest import PG_SERVER

ROOT = Path(__file__).parent.parent
SAMPLES = ["chinook", "sakila"]


def load(name):
    return tomllib.loads((ROOT / "ground_truth" / f"{name}.toml").read_text("utf-8"))


def cases(key, names):
    return [
        pytest.param(name, item, id=f"{name}-{item.get('id') or item.get('from') or item['description']}")
        for name in names
        for item in load(name).get(key, [])
    ]


@pytest.fixture(scope="module")
def open_db():
    opened = {}

    def get(name):
        if name not in opened:
            try:
                opened[name] = connect(f"postgresql://reader:reader@{PG_SERVER}/{name}")
            except psycopg.OperationalError:
                pytest.skip(f"{name} isn't loaded")
        return opened[name]

    yield get
    for db in opened.values():
        db.close()


def count(db, query):
    return db.run_select(f"SELECT count(*) FROM ({query}) q")["rows"][0][0]


def foreign_keys(db):
    return {
        (f"{t['name']}.{fk['columns'][0]}", f"{fk['ref_table']}.{fk['ref_columns'][0]}")
        for t in db.list_tables()
        for fk in db.describe_table(t["name"])["foreign_keys"]
    }


@pytest.mark.parametrize("name, rel", cases("relationships", SAMPLES))
def test_relationship_holds(open_db, name, rel):
    db = open_db(name)
    table, col = rel["from"].split(".")
    ref_table, ref_col = rel["to"].split(".")
    used = count(db, f"SELECT 1 FROM {table} WHERE {col} IS NOT NULL")
    assert (used == 0) == rel.get("no_data", False)
    orphans = f"""
        SELECT 1 FROM {table} a
        WHERE {col} IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM {ref_table} b WHERE b.{ref_col} = a.{col})
    """
    assert count(db, orphans) == 0
    assert db.describe_table(ref_table)["primary_key"] == [ref_col]


@pytest.mark.parametrize("name", SAMPLES)
def test_relationships_match_declared_foreign_keys(open_db, name):
    declared = {
        fk for fk in foreign_keys(open_db(name)) if not fk[0].startswith("payment_p2007_")
    }
    listed = [(rel["from"], rel["to"]) for rel in load(name)["relationships"]]
    assert sorted(listed) == sorted(declared)


@pytest.mark.parametrize("name, issue", cases("issues", SAMPLES))
def test_issue_exists(open_db, name, issue):
    if issue.get("only_in") == "sqlite":
        path = ROOT / "data" / f"{name}.sqlite"
        if not path.exists():
            pytest.skip(f"{path.name} isn't downloaded")
        db = connect(str(path))
        assert count(db, issue["query"]) == issue["rows"]
        db.close()
    else:
        db = open_db(name)
        assert count(db, issue["query"]) == issue["rows"]
        # still there after seeding, so the seeded problems don't cover it up
        assert count(open_db(f"{name}_seeded"), issue["query"]) == issue["rows"]


@pytest.mark.parametrize("name, issue", cases("issues", [f"{s}_seeded" for s in SAMPLES]))
def test_seeded_issue_exists(open_db, name, issue):
    assert count(open_db(name), issue["query"]) == issue["rows"]
    assert count(open_db(name.removesuffix("_seeded")), issue["query"]) == 0


@pytest.mark.parametrize("name", SAMPLES)
def test_seeded_copy_has_no_foreign_keys(open_db, name):
    assert foreign_keys(open_db(f"{name}_seeded")) == set()


@pytest.mark.parametrize("name, item", cases("allowed", SAMPLES))
def test_allowed_finding_exists(open_db, name, item):
    assert count(open_db(name), item["query"]) == item["rows"]


@pytest.mark.parametrize("name", SAMPLES + ["chinook_seeded", "sakila_seeded", "chinook_obf", "sakila_obf"])
def test_reader_cannot_create_tables(open_db, name):
    # sakila's own script grants this to everyone. If this fails, the databases
    # were built before load_samples.py took it back, so build them again.
    row = open_db(name).run_select("SELECT has_schema_privilege('public', 'CREATE')")["rows"][0]
    assert row == (False,)
