import sqlite3
from decimal import Decimal

from schema_archaeology.db import connect
from schema_archaeology.verify import check_issue, check_relationship, key, resolve


def test_real_relationship_is_accepted(shop):
    verdict = check_relationship(shop, "orders.customer_id", "customer.id")
    assert verdict.ok
    # one order points at customer 99, and that's within the 5% allowed
    assert verdict.stats["orphans"] == 1
    assert verdict.stats["child_rows"] == 40
    assert "LEFT JOIN" in verdict.sql


def test_big_tables_without_an_index_finish_in_time(tmp_path):
    """Comparing row by row takes this past the 5 second limit, and the verifier
    then turned true relationships away. Happened on real data (fieldtest.py)."""
    conn = sqlite3.connect(tmp_path / "big.sqlite")
    conn.execute("CREATE TABLE place (id INTEGER PRIMARY KEY, code TEXT)")
    conn.execute("CREATE TABLE visit (id INTEGER PRIMARY KEY, place_code TEXT)")
    rows = [(i, f"code-{i}") for i in range(60_000)]
    conn.executemany("INSERT INTO place VALUES (?, ?)", rows)
    conn.executemany("INSERT INTO visit VALUES (?, ?)", rows)
    conn.commit()
    conn.close()
    db = connect(str(tmp_path / "big.sqlite"))
    verdict = check_relationship(db, "visit.place_code", "place.code")
    db.close()
    assert verdict.ok, verdict.reason


def test_a_null_parent_key_doesnt_hide_orphans(tmp_path):
    conn = sqlite3.connect(tmp_path / "nulls.sqlite")
    conn.execute("CREATE TABLE place (id INTEGER PRIMARY KEY, code TEXT)")
    conn.execute("CREATE TABLE visit (id INTEGER PRIMARY KEY, place_code TEXT)")
    conn.executemany("INSERT INTO place VALUES (?, ?)", [(1, "a"), (2, None)])
    conn.executemany("INSERT INTO visit VALUES (?, ?)", [(1, "a"), (2, "z"), (3, None)])
    conn.commit()
    conn.close()
    db = connect(str(tmp_path / "nulls.sqlite"))
    stats = check_relationship(db, "visit.place_code", "place.code").stats
    db.close()
    assert (stats["child_rows"], stats["orphans"]) == (2, 1)


def test_relationship_with_40_percent_orphans_is_rejected(shop):
    verdict = check_relationship(shop, "orders.broken_id", "customer.id")
    assert not verdict.ok
    assert "16 of 40" in verdict.reason and "40%" in verdict.reason


def test_parent_has_to_be_unique(shop):
    verdict = check_relationship(shop, "orders.customer_id", "customer.ref")
    assert not verdict.ok
    assert "isn't unique" in verdict.reason


def test_all_null_column_proves_nothing(shop):
    verdict = check_relationship(shop, "orders.empty_id", "customer.id")
    assert not verdict.ok
    assert "null in every row" in verdict.reason


def test_backwards_relationship_is_rejected(shop):
    # customer ids 1-5 all exist as order ids, so this one fits the data.
    # The verifier can't know it's backwards. The scorer is what catches it.
    assert check_relationship(shop, "customer.id", "orders.id").ok
    # this direction fails by itself: orders.customer_id isn't unique
    assert not check_relationship(shop, "customer.id", "orders.customer_id").ok


def test_unknown_names_are_rejected_with_a_reason(shop):
    assert "no such table" in check_relationship(shop, "nope.id", "customer.id").reason
    assert "no column" in check_relationship(shop, "orders.nope", "customer.id").reason
    assert not check_relationship(shop, "orders.id", "orders.id").ok


def test_names_match_in_any_case(shop):
    assert resolve(shop, 'ORDERS."Customer_ID"') == ("orders", "customer_id")
    assert check_relationship(shop, "Orders.Customer_Id", "CUSTOMER.ID").ok


def test_columns_that_cannot_be_compared(pg):
    # album.title is text and artist.id is an integer
    verdict = check_relationship(pg, "album.title", "artist.id")
    assert not verdict.ok
    assert "couldn't compare" in verdict.reason


def test_schema_qualified_table(pg):
    assert check_relationship(pg, "sales.orders.artist_id", "artist.id").reason == (
        "sales.orders.artist_id is null in every row"
    )


def test_issue_is_accepted_and_keys_are_kept(shop):
    verdict = check_issue(shop, "orders", "SELECT id, total FROM orders WHERE total < 0")
    assert verdict.ok
    assert verdict.keys == [(7,)]
    assert verdict.stats == {"rows": 1}


def test_issue_with_composite_key(shop):
    verdict = check_issue(shop, "line", "SELECT order_id, pos FROM line WHERE order_id = 3")
    assert verdict.ok
    assert verdict.keys == [(3, 1), (3, 2)]


def test_issue_that_returns_nothing_is_rejected(shop):
    verdict = check_issue(shop, "orders", "SELECT id FROM orders WHERE total < -999")
    assert not verdict.ok
    assert verdict.reason == "the query returns no rows"


def test_issue_with_a_broken_query_is_rejected(shop):
    assert "the query failed" in check_issue(shop, "orders", "SELECT nope FROM orders").reason
    assert "only SELECT" in check_issue(shop, "orders", "DELETE FROM orders").reason
    assert "no such table" in check_issue(shop, "nope", "SELECT 1").reason


def test_issue_has_to_return_the_primary_key(shop):
    # totals aren't order ids, even though both are numbers
    verdict = check_issue(shop, "orders", "SELECT total FROM orders WHERE total > 300")
    assert not verdict.ok
    assert "primary key (id)" in verdict.reason
    # one column where the key has two
    verdict = check_issue(shop, "line", "SELECT order_id FROM line")
    assert "must return line's primary key (order_id, pos)" in verdict.reason


def test_issue_on_a_table_without_a_key(shop):
    assert check_issue(shop, "log", "SELECT msg FROM log").ok
    # a limit the README admits: without a key, made-up rows pass too
    assert check_issue(shop, "log", "SELECT 'not in there'").ok
    assert not check_issue(shop, "log", "SELECT msg FROM log WHERE 1 = 0").ok


def test_key_makes_values_comparable():
    assert key((Decimal("5"), Decimal("2.50"), "a")) == (5, Decimal("2.50"), "a")
    assert key([3]) == (3,)


def test_five_percent_orphans_pass_and_six_do_not(tmp_path):
    path = tmp_path / "edge.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript("CREATE TABLE p (id INTEGER PRIMARY KEY); CREATE TABLE c (five INT, six INT);")
    conn.executemany("INSERT INTO p VALUES (?)", [(i,) for i in range(1, 101)])
    conn.executemany("INSERT INTO c VALUES (?, ?)",
                     [(-1 if i <= 5 else i, -1 if i <= 6 else i) for i in range(1, 101)])
    conn.commit()
    conn.close()
    db = connect(str(path))
    assert check_relationship(db, "c.five", "p.id").ok
    assert "6 of 100" in check_relationship(db, "c.six", "p.id").reason
    db.close()


def test_the_check_proves_a_claim_possible_not_true(heldout):
    """The README quotes these. Every column against every single-column key."""
    from verifier_limits import count_pairs

    from schema_archaeology.score import load_truth

    assert count_pairs(heldout, load_truth("heldout")) == (770, 48, 20)


def test_the_table_of_other_keys_counts_claims_and_pairs():
    from verifier_limits import rivals_table

    def claim(model, column, rivals, true):
        return {"model": model, "pair": ("shop", column, "p.id"), "rivals": rivals, "true": true}

    opus, haiku = "claude-opus-5-6", "claude-haiku-5-5"
    text = rivals_table([claim(opus, "a.x", 0, True), claim(haiku, "a.x", 0, True),
                         claim(haiku, "b.y", 4, False), claim(haiku, "b.y", 4, False),
                         claim(opus, "c.z", 5, True), claim(haiku, "d.w", 40, False)])
    assert text.splitlines() == [
        "| Other keys that fit | Accepted claims | False | Haiku 5.5 | Opus 5.6 | "
        "Different pairs | False pairs |",
        "|---|---|---|---|---|---|---|",
        "| none | 2 | 0 | 0 of 1 | 0 of 1 | 1 | 0 |",
        "| 1 to 4 | 2 | 2 | 2 of 2 | 0 of 0 | 1 | 1 |",
        "| 5 or more | 2 | 1 | 1 of 1 | 0 of 1 | 2 | 1 |",
    ]
