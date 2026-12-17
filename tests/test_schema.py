import pytest

from schema_archaeology.db import QueryError, connect


def test_list_tables(db):
    tables = {t["name"]: t["type"] for t in db.list_tables()}
    tables.pop("sales.orders", None)  # postgres only
    assert tables == {
        "artist": "table",
        "album": "table",
        "track": "table",
        "play": "table",
        'Odd "Name': "table",
        "album_names": "view",
    }


def test_describe_columns(db):
    album = db.describe_table("album")
    assert [(c["name"], c["type"].lower(), c["nullable"]) for c in album["columns"]] == [
        ("id", "integer", False),
        ("title", "text", True),
        ("artist_id", "integer", False),
    ]
    assert album["primary_key"] == ["id"]


def test_foreign_key_without_a_column_uses_the_primary_key(db):
    assert db.describe_table("album")["foreign_keys"] == [
        {"columns": ["artist_id"], "ref_table": "artist", "ref_columns": ["id"]}
    ]


def test_composite_keys(db):
    assert db.describe_table("track")["primary_key"] == ["album_id", "position"]
    assert db.describe_table("play")["foreign_keys"] == [
        {
            "columns": ["track_album", "track_position"],
            "ref_table": "track",
            "ref_columns": ["album_id", "position"],
        }
    ]


def test_view_has_no_keys(db):
    view = db.describe_table("album_names")
    assert [c["name"] for c in view["columns"]] == ["title"]
    assert view["primary_key"] == []
    assert view["foreign_keys"] == []


def test_unknown_table(db):
    with pytest.raises(QueryError, match="no such table"):
        db.describe_table("nope")


def test_postgres_other_schemas(pg):
    assert "sales.orders" in [t["name"] for t in pg.list_tables()]
    assert pg.describe_table("sales.orders")["foreign_keys"][0]["ref_table"] == "artist"


def test_missing_sqlite_file_is_not_created(tmp_path):
    path = tmp_path / "missing.sqlite"
    with pytest.raises(FileNotFoundError):
        connect(str(path))
    assert not path.exists()
