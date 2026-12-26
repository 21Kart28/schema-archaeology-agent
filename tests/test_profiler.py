import sqlite3

import pytest

from schema_archaeology.db import QueryError, QueryTimeout, connect
from schema_archaeology.profiler import profile
from schema_archaeology.profiler_issues import has_shape, shape


@pytest.fixture
def bills(tmp_path):
    """A function that builds 40 bills with two lines each, and profiles them.

    broken is how many bills have a wrong total. Every line is right.
    """
    def build(broken, change=""):
        path = tmp_path / f"bills{broken}.sqlite"
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE bill (id INTEGER PRIMARY KEY, net NUMERIC, tax NUMERIC, gross NUMERIC,
                               code TEXT, mail TEXT);
            CREATE TABLE line (id INTEGER PRIMARY KEY, bill_id INTEGER, qty INTEGER,
                               price NUMERIC, amount NUMERIC);
        """)
        for i in range(1, 41):
            # tax is a square, so gross and net don't differ by the same amount twice
            net, tax = 10 * i + 7 * (i % 3), i * i / 4
            gross = net + tax + (3 if i <= broken else 0)
            conn.execute("INSERT INTO bill VALUES (?, ?, ?, ?, ?, ?)",
                         (i, net, tax, gross, f"AB-{100 + i}", f"{'x' * (i % 9)}y{i}@mail.example"))
            for n, qty, price in ((1, 2 + i % 3, 2.5), (2, 1, None)):
                amount = qty * price if price else net - (2 + i % 3) * 2.5
                conn.execute("INSERT INTO line VALUES (?, ?, ?, ?, ?)",
                             (2 * i + n, i, qty, price or amount, amount))
        conn.executescript(change)
        conn.commit()
        conn.close()
        db = connect(str(path))
        found = [(i["description"], [r[0] for r in db.run_select(i["evidence_query"])["rows"]])
                 for i in profile(db)["issues"]]
        db.close()
        return found
    return build


def test_clean_data_has_no_issues(bills):
    assert bills(broken=0) == []


def test_a_column_that_adds_two_others(bills):
    assert bills(broken=2) == [("gross is net + tax except in a few rows", [1, 2])]


def test_a_column_that_multiplies_two_others(bills):
    found = bills(0, "UPDATE line SET price = price + 1 WHERE id IN (13, 20)")
    assert found == [("amount is qty * price except in a few rows", [13, 20])]


def test_a_total_that_adds_up_its_lines(bills):
    # the bill and its parts are wrong together, so only the lines give it away
    found = bills(0, "UPDATE bill SET net = net + 5, gross = gross + 5 WHERE id = 9")
    assert found == [("net is the sum of amount in line except in a few rows", [9])]


def test_arithmetic_that_holds_in_60_percent_of_rows_is_no_rule(bills):
    assert bills(broken=16) == []


def test_multiplying_by_one_is_no_rule(bills):
    # amount = qty * price holds in all but two rows, but so does amount = price
    found = bills(0, "UPDATE line SET qty = 1, price = amount; "
                     "UPDATE line SET price = price + 1 WHERE id IN (13, 20)")
    assert not any("qty" in text for text, _ in found)


def test_a_code_with_another_shape(bills):
    found = bills(0, "UPDATE bill SET code = '7/AB' WHERE id = 5")
    assert found == [("code looks like AA-999 except in a few rows", [5])]


def test_a_mark_that_is_missing(bills):
    # the addresses differ in length, so all they share is the @ and the dot
    found = bills(0, "UPDATE bill SET mail = 'y7mail.example' WHERE id = 7")
    assert found == [("mail has no @ in a few rows", [7])]


def test_shapes_mean_the_same_in_python_and_sql(db):
    for value, other in [("AB-120", "AB-12"), ("2024-01-31", "31/01/2024"), ("a[b]*?", "a.b.c."),
                         ("O'Neil", "ONeil")]:
        wanted = shape(value)
        quoted = [v.replace("'", "''") for v in (value, other)]
        checks = ", ".join(has_shape(db, f"'{v}'", wanted) for v in quoted)
        yes, no = db.run_select(f"SELECT {checks}")["rows"][0]
        assert yes and not no, value


def test_an_unusual_key_is_used_when_the_declared_one_does_not_fit(tmp_path):
    path = tmp_path / "codes.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE country (id INTEGER PRIMARY KEY, code TEXT);
        CREATE TABLE port (id INTEGER PRIMARY KEY, country TEXT);
        INSERT INTO country VALUES (1, 'NO'), (2, 'SE'), (3, 'DK');
        INSERT INTO port VALUES (1, 'NO'), (2, 'NO'), (3, 'DK'), (4, 'SE');
    """)
    conn.close()
    db = connect(str(path))
    assert [(r["from"], r["to"]) for r in profile(db)["relationships"]] == [
        ("port.country", "country.code")]
    db.close()


def test_a_query_that_is_too_slow_costs_one_finding(heldout, monkeypatch, capsys):
    before = profile(heldout)["issues"]
    slow = next(i for i in before if i["kind"] == "bad_value")
    run_select = heldout.run_select

    def slower(query, *args, **kwargs):
        if query == slow["evidence_query"]:
            raise QueryError("query took longer than 5s")
        return run_select(query, *args, **kwargs)

    monkeypatch.setattr(heldout, "run_select", slower)
    assert profile(heldout)["issues"] == [i for i in before if i != slow]
    assert f"left out: {slow['table']}: {slow['description']}" in capsys.readouterr().err


def test_a_table_that_cannot_be_counted_is_named(heldout, monkeypatch, capsys):
    run_select = heldout.run_select

    def no_orders(query, *args, **kwargs):
        if query.startswith("SELECT count(*), count(") and query.endswith('FROM "ORDHDR"'):
            raise QueryTimeout("query took longer than 5s")
        return run_select(query, *args, **kwargs)

    monkeypatch.setattr(heldout, "run_select", no_orders)
    found = profile(heldout)
    assert not any(r["from"].startswith("ORDHDR.") for r in found["relationships"])
    assert ("left out: ORDHDR: its columns couldn't be counted (query took longer than 5s)"
            in capsys.readouterr().err)


def test_a_check_that_ran_out_of_time_is_named(heldout, monkeypatch, capsys):
    run_select = heldout.run_select

    def slow_counts(query, *args, **kwargs):
        if "trim(" in query and query.startswith("SELECT count(*) FROM"):
            raise QueryTimeout("query took longer than 5s")
        return run_select(query, *args, **kwargs)

    monkeypatch.setattr(heldout, "run_select", slow_counts)
    profile(heldout)
    assert "left out: a check that query took longer than 5s: SELECT count(*) FROM" in (
        capsys.readouterr().err)


@pytest.fixture
def hotel(postgres_url, postgres_admin):
    """Four tables in the test database with types SQLite doesn't have: json and uuid."""
    import psycopg

    with psycopg.connect(postgres_admin) as conn:
        conn.execute("""
            CREATE TABLE guest (id integer PRIMARY KEY, prefs json);
            CREATE TABLE stay (id integer PRIMARY KEY, guest_id integer);
            CREATE TABLE door (id uuid PRIMARY KEY);
            CREATE TABLE entry (id integer PRIMARY KEY, door_id uuid);
            INSERT INTO guest SELECT i, '{}' FROM generate_series(1, 30) i;
            INSERT INTO stay SELECT i, 1 + i % 30 FROM generate_series(1, 90) i;
            INSERT INTO door SELECT md5(i::text)::uuid FROM generate_series(1, 30) i;
            INSERT INTO entry SELECT i, md5((1 + i % 30)::text)::uuid FROM generate_series(1, 90) i;
        """)
    db = connect(postgres_url)
    yield db
    db.close()
    with psycopg.connect(postgres_admin) as conn:
        conn.execute("DROP TABLE guest, stay, door, entry")


def test_a_column_that_cannot_be_compared_does_not_hide_its_table(hotel):
    # count(DISTINCT prefs) fails for json, and used to take the whole table with it
    found = [(r["from"], r["to"]) for r in profile(hotel)["relationships"]]
    assert ("stay.guest_id", "guest.id") in found


def test_uuid_keys_are_tried(hotel):
    found = [(r["from"], r["to"]) for r in profile(hotel)["relationships"]]
    assert ("entry.door_id", "door.id") in found
