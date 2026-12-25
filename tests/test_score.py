import json
from pathlib import Path

import psycopg
import pytest

from schema_archaeology.db import connect
from schema_archaeology.score import load_truth, main, overlap, score

from conftest import PG_SERVER

SEEDED = ["chinook_seeded", "sakila_seeded"]


class Report:
    """Builds a report the way the agent would, one logged query at a time."""

    def __init__(self):
        self.data = {"queries": [], "relationships": [], "issues": []}

    def query(self, sql):
        id_ = f"q{len(self.data['queries']) + 1}"
        self.data["queries"].append({"id": id_, "sql": sql})
        return id_

    def relationship(self, from_, to, sql=None):
        if sql is None:
            table, ref_table = from_.split(".")[0], to.split(".")[0]
            sql = f"SELECT count(*) FROM {table} a JOIN {ref_table} b ON true"
        self.data["relationships"].append(
            {"from": from_, "to": to, "evidence": [self.query(sql)]}
        )

    def issue(self, table, sql):
        self.data["issues"].append(
            {"table": table, "description": "something", "evidence": self.query(sql)}
        )


def perfect(truth):
    report = Report()
    for rel in truth["relationships"]:
        report.relationship(rel["from"], rel["to"])
    for issue in truth["issues"]:
        if "only_in" not in issue:
            report.issue(issue["table"], issue["query"])
    return report


@pytest.fixture(scope="module")
def dbs():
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


@pytest.fixture
def chinook(dbs):
    truth = load_truth("chinook_seeded")
    return lambda report: score(report.data, truth, dbs("chinook_seeded"))


@pytest.mark.parametrize("name", SEEDED)
def test_perfect_report(dbs, name):
    truth = load_truth(name)
    report = perfect(truth)
    result = score(report.data, truth, dbs(name))
    assert result["relationships"]["precision"] == 1
    assert result["relationships"]["recall"] == 1
    assert result["issues"]["recall"] == 1
    assert result["hallucinated"] == 0
    assert result["issues"]["unmatched"] == []
    assert result["queries_per_fact"] == 1


def test_empty_report(chinook):
    result = chinook(Report())
    assert result["relationships"]["precision"] is None
    assert result["relationships"]["recall"] == 0
    assert len(result["relationships"]["missed"]) == 11
    assert result["issues"]["recall"] == 0
    assert result["hallucinated"] == 0
    assert result["queries_per_fact"] is None


def test_seeded_truth_includes_the_original_issues():
    ids = [issue["id"] for issue in load_truth("chinook_seeded")["issues"]]
    assert "duplicate-playlists" in ids
    assert "albums-without-artist" in ids
    assert "albums-without-artist" not in [i["id"] for i in load_truth("chinook")["issues"]]


def test_names_match_in_any_style(chinook):
    report = Report()
    report.relationship("Album.ArtistId", "Artist.ArtistId")
    report.relationship('public."invoice_line".TRACK_ID', "public.track.track_id")
    result = chinook(report)
    assert result["relationships"]["found"] == [
        "album.artist_id -> artist.artist_id",
        "invoice_line.track_id -> track.track_id",
    ]


def test_wrong_relationship(chinook):
    report = Report()
    report.relationship("album.artist_id", "artist.artist_id")
    report.relationship("track.genre_id", "artist.artist_id")
    result = chinook(report)
    assert result["relationships"]["precision"] == 0.5
    assert result["relationships"]["wrong"] == ["track.genre_id -> artist.artist_id"]
    assert result["hallucinated"] == 1


def test_backwards_relationship_is_wrong(chinook):
    report = Report()
    report.relationship("artist.artist_id", "album.artist_id")
    assert chinook(report)["relationships"]["found"] == []


def test_relationship_needs_evidence(chinook):
    report = Report()
    report.data["relationships"] = [
        {"from": "album.artist_id", "to": "artist.artist_id"},
        {"from": "track.album_id", "to": "album.album_id", "evidence": ["q99"]},
    ]
    # a query that never touches genre doesn't back this up
    report.relationship("track.genre_id", "genre.genre_id", "SELECT count(*) FROM track")
    result = chinook(report)
    assert result["relationships"]["found"] == []
    assert len(result["relationships"]["unsupported"]) == 3
    assert result["relationships"]["precision"] == 0
    assert result["hallucinated"] == 3


def test_repeated_relationship_counts_once(chinook):
    report = Report()
    report.relationship("album.artist_id", "artist.artist_id")
    report.relationship("Album.ArtistId", "Artist.ArtistId")
    result = chinook(report)
    assert result["relationships"]["found"] == ["album.artist_id -> artist.artist_id"]
    assert result["relationships"]["precision"] == 1


def test_null_only_relationship_is_optional(dbs):
    truth = load_truth("sakila_seeded")
    report = perfect(truth)
    report.data["relationships"] = [
        r for r in report.data["relationships"] if r["from"] != "film.original_language_id"
    ]
    result = score(report.data, truth, dbs("sakila_seeded"))
    assert result["relationships"]["recall"] == 1
    assert result["relationships"]["missed"] == []


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM track",
        "SELECT track_id FROM no_such_table",
        "SELECT track_id FROM track WHERE milliseconds < -999999999",
    ],
)
def test_issue_that_does_not_hold_up(chinook, sql):
    report = Report()
    report.issue("track", sql)
    result = chinook(report)
    assert len(result["issues"]["failed"]) == 1
    assert result["issues"]["found"] == []
    assert result["hallucinated"] == 1


def test_issue_without_a_query(chinook):
    report = Report()
    report.data["issues"] = [{"table": "track", "evidence": "q99"}, {"table": "track"}]
    assert chinook(report)["hallucinated"] == 2


def test_issue_not_in_ground_truth(chinook):
    report = Report()
    report.issue("artist", "SELECT artist_id FROM artist WHERE artist_id < 5")
    result = chinook(report)
    assert len(result["issues"]["unmatched"]) == 1
    assert result["issues"]["failed"] == []
    assert result["hallucinated"] == 0


def test_issue_found_with_a_different_query(chinook):
    report = Report()
    report.issue(
        "Album",
        """
        SELECT a.album_id, a.title FROM album a
        LEFT JOIN artist r ON r.artist_id = a.artist_id
        WHERE r.artist_id IS NULL
        """,
    )
    assert chinook(report)["issues"]["found"] == ["albums-without-artist"]


def test_one_of_each_duplicate_pair_is_enough(chinook):
    report = Report()
    report.issue(
        "customer",
        """
        SELECT max(customer_id) FROM customer GROUP BY email HAVING count(*) > 1
        """,
    )
    assert chinook(report)["issues"]["found"] == ["duplicate-customers"]


def test_issue_with_too_few_or_too_many_rows(chinook):
    report = Report()
    report.issue("track", "SELECT track_id FROM track WHERE track_id = 310")
    report.issue("track", "SELECT track_id FROM track")
    result = chinook(report)
    assert result["issues"]["found"] == []
    assert len(result["issues"]["unmatched"]) == 2


def test_just_under_half_the_rows_is_not_enough(chinook):
    # 5 of the 11 bad lines and nothing else, then all 11 plus 12 innocent ones
    report = Report()
    report.issue("invoice_line", "SELECT invoice_line_id FROM invoice_line WHERE invoice_line_id IN "
                                 "(200, 400, 600, 800, 1000)")
    report.issue("invoice_line", "SELECT invoice_line_id FROM invoice_line "
                                 "WHERE invoice_line_id % 200 = 0 OR invoice_line_id <= 12")
    result = chinook(report)
    assert result["issues"]["found"] == [] and result["false"] == 2


def test_issue_on_the_wrong_table(chinook):
    report = Report()
    report.issue("invoice", "SELECT track_id FROM track WHERE milliseconds <= 0")
    assert chinook(report)["issues"]["found"] == []


def test_composite_key_issue(dbs):
    truth = load_truth("sakila_seeded")
    report = Report()
    report.issue("film_actor", "SELECT actor_id, film_id FROM film_actor WHERE actor_id = 5")
    result = score(report.data, truth, dbs("sakila_seeded"))
    assert result["issues"]["found"] == ["film-actors-without-actor"]


def test_issue_with_more_than_100_rows(dbs):
    truth = load_truth("sakila_seeded")
    report = Report()
    report.issue("address", "SELECT address_id FROM address WHERE district = ' '")
    result = score(report.data, truth, dbs("sakila_seeded"))
    assert "blank-districts" in result["issues"]["found"]


def test_queries_per_fact(chinook):
    report = Report()
    report.relationship("album.artist_id", "artist.artist_id")
    report.issue("track", "SELECT track_id FROM track WHERE milliseconds <= 0")
    for _ in range(4):
        report.query("SELECT 1")
    result = chinook(report)
    assert result["queries"] == 6
    assert result["queries_per_fact"] == 3


def test_overlap():
    assert overlap([(1, "a"), (2, "b")], {(1,), (2,)}) == 1
    assert overlap([(1,)], {(1,), (2,)}) == 0.5
    assert overlap([(3,)], {(1,), (2,)}) == 0


def test_sqlite():
    path = Path(__file__).parent.parent / "data" / "chinook.sqlite"
    if not path.exists():
        pytest.skip("chinook isn't downloaded")
    truth = load_truth("chinook")
    report = Report()
    for rel in truth["relationships"]:
        report.relationship(rel["from"], rel["to"])
    report.issue("Customer", "SELECT CustomerId FROM Customer WHERE City LIKE '% '")
    db = connect(str(path))
    result = score(report.data, truth, db)
    db.close()
    assert result["relationships"]["recall"] == 1
    assert result["issues"]["found"] == ["customer-city-whitespace"]
    assert result["issues"]["missed"] == ["invoice-city-whitespace"]


def test_command_line(dbs, tmp_path, capsys):
    dbs("chinook_seeded")
    report = perfect(load_truth("chinook_seeded"))
    report.data["relationships"].pop()
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report.data), "utf-8")
    main([str(path), f"postgresql://reader:reader@{PG_SERVER}/chinook_seeded", "chinook_seeded"])
    out = capsys.readouterr().out
    assert "relationship recall     0.91" in out
    assert "missed relationships:\n  track.media_type_id -> media_type.media_type_id" in out


def test_f1_counts_relationships_and_issues_together(chinook):
    report = Report()
    report.relationship("album.artist_id", "artist.artist_id")
    report.relationship("track.genre_id", "artist.artist_id")  # wrong
    report.issue("track", "SELECT track_id FROM track WHERE milliseconds <= 0")
    report.issue("artist", "SELECT artist_id FROM artist WHERE artist_id < 5")  # not a problem
    result = chinook(report)
    assert (result["correct"], result["false"], result["missed"]) == (2, 2, 18)
    assert result["precision"] == 0.5
    assert result["recall"] == 0.1
    assert result["f1"] == pytest.approx(2 * 0.5 * 0.1 / 0.6)


def test_f1_of_perfect_and_empty_reports(dbs, chinook):
    assert chinook(Report())["f1"] == 0
    for name in SEEDED:
        truth = load_truth(name)
        assert score(perfect(truth).data, truth, dbs(name))["f1"] == 1


def test_allowed_finding_is_not_a_false_claim(chinook):
    report = Report()
    report.issue(
        "track",
        """
        SELECT a.track_id FROM track a JOIN track b
        ON a.name = b.name AND a.album_id = b.album_id AND a.track_id != b.track_id
        """,
    )
    result = chinook(report)
    assert len(result["issues"]["allowed"]) == 1
    assert result["issues"]["unmatched"] == [] and result["false"] == 0


def test_one_claim_finds_one_issue(dbs):
    # district and phone are both blank in every address: same rows, two problems
    truth = load_truth("sakila_seeded")
    report = Report()
    report.issue("address", "SELECT address_id FROM address WHERE trim(district) = ''")
    result = score(report.data, truth, dbs("sakila_seeded"))
    assert result["issues"]["found"] == ["blank-districts"]
    report.issue("address", "SELECT address_id FROM address WHERE trim(phone) = ''")
    result = score(report.data, truth, dbs("sakila_seeded"))
    assert result["issues"]["found"] == ["blank-districts", "blank-phones"]


def test_ground_truth_can_list_keys_instead_of_a_query(chinook, dbs):
    truth = {
        "relationships": [],
        "issues": [{"id": "short", "table": "track", "keys": [[310], [1204], [2077], [2950]]}],
        "allowed": [{"table": "artist", "keys": [[1], [2]]}],
    }
    report = Report()
    report.issue("track", "SELECT track_id FROM track WHERE milliseconds <= 0")
    report.issue("artist", "SELECT artist_id FROM artist WHERE artist_id <= 2")
    result = score(report.data, truth, dbs("chinook_seeded"))
    assert result["issues"]["found"] == ["short"] and result["f1"] == 1
    assert len(result["issues"]["allowed"]) == 1


def test_the_same_query_twice_is_one_claim(dbs):
    # the blank districts and phones again, but one query with two descriptions
    report = Report()
    for _ in range(2):
        report.issue("address", "SELECT address_id FROM address WHERE trim(phone) = ''")
    result = score(report.data, load_truth("sakila_seeded"), dbs("sakila_seeded"))
    assert len(result["issues"]["found"]) == 1
