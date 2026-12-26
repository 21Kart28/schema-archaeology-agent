"""The profiler's checks for bad data. Like the rest of it, they never read a name.

Most of them look for a rule that nearly every row follows, and report the rows
that don't:

- a date that comes before another date in nearly every row
- a column that is another two added up or multiplied (total = price * quantity)
- a column that adds up a column of the rows pointing at it (an invoice's total
  and its lines)
- a text column whose values all look alike (AA-999), or all contain the same
  mark (an email's @)

The profiler doesn't know that the column is a total or an email. It only sees
that a few rows break a rule the others keep.

The limits were set on Chinook and Sakila. The other databases played no part.
"""

import re
import sys
from collections import Counter
from itertools import combinations

from .db import PostgresDB, QueryError, QueryTimeout, quote
from .verify import ALL_ROWS, sql_name

# A column counts as nearly unique above this share of distinct values.
NEARLY_UNIQUE = 0.95
# "Rare" for the bad value checks: at most this share of the rows.
RARE = 0.02
# Arithmetic and shapes have to hold in at least this share of the rows. Lower
# and Chinook's state codes (93% are two letters) would count as a rule.
HOLDS = 0.95
# Fewer rows than this can follow any rule by luck.
MIN_ROWS = 20
# So can a column with only a few different values, like a 0/1 flag.
MIN_DISTINCT = 5
# Two amounts are equal within half a cent of rounding, and a bit for floats.
TOLERANCE = 0.006


def find_issues(db, info, columns, relationships, by_table):
    """Candidate issues for one table: (kind, description, query).

    columns are this table's, by_table has every table's.
    """
    table = info["name"]
    if not info["primary_key"] or not columns:
        return []
    t = sql_name(db, table)
    pk = ", ".join(quote(c) for c in info["primary_key"])
    found = orphans(db, table, relationships)
    for col in columns:
        found += odd_values(db, t, col)
        found += odd_shapes(db, t, col)
    found += date_order(db, t, columns)
    found += arithmetic(db, t, columns)
    found += sums(db, table, columns, relationships, by_table)
    return [(kind, text, f"SELECT {pk} FROM {t} WHERE {where}") for kind, text, where in found]


def first_row(db, sql, width=1):
    """The one row of a query full of counts, or zeros if it can't run."""
    try:
        return db.run_select(sql)["rows"][0]
    except QueryTimeout as e:
        # zeros mean "no such rows", and a check that ran out of time didn't find that
        print(f"left out: a check that {e}: {' '.join(sql.split())[:120]}", file=sys.stderr)
        return (0,) * width
    except QueryError:
        return (0,) * width  # a type the check doesn't apply to, like trim() on an array


def count(db, t, where):
    return first_row(db, f"SELECT count(*) FROM {t} WHERE {where}")[0]


def a_few_break_it(held, rows):
    return rows >= MIN_ROWS and HOLDS <= held / rows < 1


def orphans(db, table, relationships):
    found = []
    t = sql_name(db, table)
    for rel in relationships:
        child, child_col = rel["from"].rsplit(".", 1)
        parent, parent_col = rel["to"].rsplit(".", 1)
        if child == table and rel["orphans"]:
            c = quote(child_col)
            where = (
                f"{c} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {sql_name(db, parent)} p "
                f"WHERE p.{quote(parent_col)} = {t}.{c})"
            )
            found.append(("orphan", f"{child_col} points at rows missing from {parent}", where))
    return found


def odd_values(db, t, col):
    """Blank, repeated, negative and future values in one column."""
    c, name = quote(col["name"]), col["name"]
    rows, filled = col["rows"], col["filled"]
    now = "now()" if isinstance(db, PostgresDB) else "datetime('now')"
    found = []
    if col["family"] == "text":
        if count(db, t, f"{c} != trim({c})"):
            found.append(("bad_value", f"{name} is blank or padded with spaces",
                          f"{c} != trim({c})"))
        if (filled >= 10 and not col["unique"]
                and NEARLY_UNIQUE <= col["distinct"] / filled < 1):
            where = f"{c} IN (SELECT {c} FROM {t} GROUP BY {c} HAVING count(*) > 1)"
            found.append(("duplicate", f"{name} is nearly unique but some values repeat", where))
    if col["family"] in ("int", "number") and not col["unique"]:
        if 0 < count(db, t, f"{c} <= 0") <= RARE * rows:
            found.append(("bad_value", f"{name} is zero or negative in a few rows", f"{c} <= 0"))
    if col["family"] == "date":
        if 0 < count(db, t, f"{c} > {now}") <= RARE * rows:
            found.append(("bad_value", f"{name} is in the future", f"{c} > {now}"))
    return found


def date_order(db, t, columns):
    """Pairs of dates that are in the same order in nearly every row."""
    found = []
    dates = [col["name"] for col in columns if col["family"] == "date"]
    for a in dates:
        for b in dates:
            ca, cb = quote(a), quote(b)
            both = count(db, t, f"{ca} IS NOT NULL AND {cb} IS NOT NULL")
            if a == b or both < MIN_ROWS:
                continue
            if 0 < count(db, t, f"{ca} > {cb}") <= RARE * both:
                found.append(("bad_value", f"{a} is after {b} in a few rows", f"{ca} > {cb}"))
    return found


def shape(value):
    """'Ab-120' becomes 'AA-999'."""
    return re.sub("[A-Za-z]", "A", re.sub("[0-9]", "9", value))


def odd_shapes(db, t, col):
    """Values that don't look like the rest of their column.

    Looking alike is one of two things: the same shape from end to end, like
    codes and dates, or the same mark somewhere in the value, like an email's @.
    Spaces aren't a mark, a one-word title is fine.
    """
    # SQLite keeps dates as text and takes any format, so they're checked too
    if col["family"] not in ("text", "date"):
        return []
    c, name = quote(col["name"]), col["name"]
    try:
        rows = db.run_select(f"SELECT {c} FROM {t} WHERE {c} IS NOT NULL",
                             limit=ALL_ROWS, cap=ALL_ROWS)["rows"]
    except QueryError:
        return []
    # blank and padded values are reported by odd_values already
    shapes = Counter(shape(v.strip(" ")) for (v,) in rows if isinstance(v, str) and v.strip(" "))
    total = sum(shapes.values())
    if not total:
        return []

    common, held = shapes.most_common(1)[0]
    if held / total >= HOLDS:
        if a_few_break_it(held, total):
            return [("bad_value", f"{name} looks like {common} except in a few rows",
                     f"trim({c}) != '' AND NOT {has_shape(db, f'trim({c})', common)}")]
        return []

    marks = Counter()
    for text, n in shapes.items():
        for mark in set(re.sub(r"[\w\s]", "", text)):
            marks[mark] += n
    return [("bad_value", f"{name} has no {mark} in a few rows",
             f"trim({c}) != '' AND {c} = replace({c}, {literal(mark)}, '')")
            for mark, held in sorted(marks.items()) if a_few_break_it(held, total)]


def literal(text):
    return "'" + text.replace("'", "''") + "'"


def has_shape(db, value, wanted):
    """SQL that is true if value has this shape: a regex, or a GLOB in SQLite."""
    classes = {"A": "[A-Za-z]", "9": "[0-9]"}
    if isinstance(db, PostgresDB):
        pattern = "".join(classes.get(ch) or re.escape(ch) for ch in wanted)
        return f"{value} ~ {literal(f'^{pattern}$')}"
    pattern = "".join(classes.get(ch) or (f"[{ch}]" if ch in "*?[" else ch) for ch in wanted)
    return f"{value} GLOB {literal(pattern)}"


def arithmetic(db, t, columns):
    """Rows where c isn't a + b or a * b, although it is in nearly all others."""
    numeric = [col for col in columns if col["family"] in ("int", "number")]
    if len(numeric) < 3:
        return []
    names = ", ".join(quote(col["name"]) for col in numeric)
    try:
        rows = db.run_select(f"SELECT {names} FROM {t}", limit=200, cap=200)["rows"]
    except QueryError:
        return []
    # A table with 15 numbers has 2,730 combinations. The first 200 rows rule out
    # nearly all of them, and the database checks the rest on every row.
    rows = [[float(v) if v is not None and not isinstance(v, str) else None for v in row]
            for row in rows]
    found = []
    for i, target in enumerate(numeric):
        if target["distinct"] < MIN_DISTINCT:
            continue
        for a, b in combinations([n for n in range(len(numeric)) if n != i], 2):
            filled = [(r[i], r[a], r[b]) for r in rows if None not in (r[i], r[a], r[b])]
            for op in "+*":
                near = sum(abs(z - (x + y if op == "+" else x * y)) < TOLERANCE
                           for z, x, y in filled)
                if not filled or near < 0.8 * len(filled):
                    continue
                c, ca, cb = (quote(numeric[n]["name"]) for n in (i, a, b))
                # 1.0 * keeps two integers from overflowing
                off = f"abs({c} - (1.0 * {ca} {op} {cb}))"
                total, held, same_a, same_b = first_row(db, f"""
                    SELECT count({off}),
                           count(CASE WHEN {off} < {TOLERANCE} THEN 1 END),
                           count(CASE WHEN abs({c} - {ca}) < {TOLERANCE} THEN 1 END),
                           count(CASE WHEN abs({c} - {cb}) < {TOLERANCE} THEN 1 END)
                    FROM {t} WHERE {off} IS NOT NULL""", 4)
                # adding a column of zeros or multiplying by ones proves nothing
                if a_few_break_it(held, total) and max(same_a, same_b) < HOLDS * total:
                    text = (f"{target['name']} is {numeric[a]['name']} {op} "
                            f"{numeric[b]['name']} except in a few rows")
                    found.append(("mismatch", text, f"{off} >= {TOLERANCE}"))
    return found


def sums(db, table, columns, relationships, by_table):
    """Rows whose number isn't the sum of the rows pointing at them, though it
    is for nearly all others."""
    totals = [col["name"] for col in columns
              if col["family"] in ("int", "number") and col["distinct"] >= MIN_DISTINCT]
    found = []
    for rel in relationships:
        child, child_col = rel["from"].rsplit(".", 1)
        parent, parent_col = rel["to"].rsplit(".", 1)
        parts = [col["name"] for col in by_table[child]
                 if col["family"] in ("int", "number") and col["name"] != child_col]
        if parent != table or not totals or not parts:
            continue
        key, points_at = quote(parent_col), quote(child_col)

        def joined(added):
            return (f"{sql_name(db, table)} p JOIN (SELECT {points_at} AS k, count(*) AS n, "
                    f"{added} FROM {sql_name(db, child)} GROUP BY {points_at}) s ON s.k = p.{key}")

        # every total against every part, in one query
        pairs = [(total, part, f"abs(p.{quote(total)} - s.s{i})")
                 for total in totals for i, part in enumerate(parts)]
        wanted = ", ".join(f"count({off}), count(CASE WHEN {off} < {TOLERANCE} THEN 1 END)"
                           for _, _, off in pairs)
        everything = ", ".join(f"sum({quote(part)}) AS s{i}" for i, part in enumerate(parts))
        parents, single, *counts = first_row(
            db, f"SELECT count(*), count(CASE WHEN s.n = 1 THEN 1 END), {wanted} "
                f"FROM {joined(everything)}", 2 + 2 * len(pairs))
        # one row per parent is a copy, nothing is added up
        if single >= HOLDS * parents:
            continue
        for (total, part, _), rows, held in zip(pairs, counts[::2], counts[1::2]):
            if a_few_break_it(held, rows):
                bad = (f"SELECT p.{key} FROM {joined(f'sum({quote(part)}) AS total')} "
                       f"WHERE abs(p.{quote(total)} - s.total) >= {TOLERANCE}")
                found.append(("mismatch",
                              f"{total} is the sum of {part} in {child} except in a few rows",
                              f"{key} IN ({bad})"))
    return found
