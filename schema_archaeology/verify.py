"""Checks the harness runs on every claim before it's accepted.

The model is never trusted. When it says "album.artist_id points at
artist.artist_id" the harness doesn't look at what the model saw, it runs its
own query here. When it reports bad rows, its query is run again and the rows
it returns have to be real rows of that table.

Both checks return a Verdict. If ok is False, reason goes back to the model so
it can fix the claim or drop it.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from .db import PostgresDB, QueryError, quote

ALL_ROWS = 1_000_000

# Real foreign keys in messy data aren't perfectly clean. A few invoice lines
# pointing at deleted tracks shouldn't stop track_id from being a relationship,
# but 40% of rows pointing nowhere means it isn't one.
MAX_ORPHAN_SHARE = 0.05


@dataclass
class Verdict:
    ok: bool
    reason: str = ""
    sql: str = ""  # the query the harness ran, kept as the claim's evidence
    stats: dict = field(default_factory=dict)
    keys: list = field(default_factory=list)  # for issues: keys of the bad rows


def sql_name(db, table):
    """Quote a table name. In postgres 'sales.orders' is schema.table."""
    if isinstance(db, PostgresDB):
        return ".".join(quote(part) for part in table.split("."))
    return quote(table)


def clean(name):
    return name.strip().replace('"', "").lower().removeprefix("public.")


def find_table(db, name):
    """The table's real name, matched ignoring case. None if there isn't one."""
    for table in db.list_tables():
        if clean(table["name"]) == clean(name):
            return table["name"]
    return None


def resolve(db, dotted):
    """Turn 'Album.ArtistId' into the real (table, column) names."""
    table_part, _, column_part = dotted.rpartition(".")
    table = find_table(db, table_part)
    if table is None:
        raise QueryError(f"no such table: {table_part or dotted}")
    for column in db.describe_table(table)["columns"]:
        if clean(column["name"]) == clean(column_part):
            return table, column["name"]
    raise QueryError(f"table {table} has no column {column_part}")


def key(row):
    """Row values in a form that compares equal across drivers and JSON."""
    return tuple(
        int(v) if isinstance(v, Decimal) and v == v.to_integral_value() else v for v in row
    )


def check_relationship(db, from_, to):
    """Does every value in the child column exist in the parent column?

    from_ is the child ('album.artist_id'), to is the parent it points at
    ('artist.artist_id'). Three things have to hold:

    1. the parent column is unique, otherwise it can't identify a row
    2. the child column has some values, an all-null column proves nothing
    3. at most 5% of the child rows point at a parent that doesn't exist
    """
    try:
        child, child_col = resolve(db, from_)
        parent, parent_col = resolve(db, to)
    except QueryError as e:
        return Verdict(False, str(e))
    if (child, child_col) == (parent, parent_col):
        return Verdict(False, "a column can't point at itself")

    c, cc = sql_name(db, child), quote(child_col)
    p, pc = sql_name(db, parent), quote(parent_col)
    # Orphans are the child rows a left join finds no parent for. NOT IN would be
    # wrong: a single NULL in the parent column and it never finds any. NOT EXISTS
    # is right but slow: without an index SQLite reads the whole parent table once
    # per child row, and on 50,000 x 86,000 rows that ran into the time limit and
    # turned true relationships away. For the join it builds an index first.
    sql = f"""
        SELECT (SELECT count(*) FROM {p} WHERE {pc} IS NOT NULL) AS parent_rows,
               (SELECT count(DISTINCT {pc}) FROM {p}) AS parent_distinct,
               (SELECT count(*) FROM {c} WHERE {cc} IS NOT NULL) AS child_rows,
               (SELECT count(DISTINCT {cc}) FROM {c}) AS child_distinct,
               (SELECT count(*) FROM {c} a
                LEFT JOIN (SELECT DISTINCT {pc} AS parent_key FROM {p}) b
                       ON b.parent_key = a.{cc}
                WHERE a.{cc} IS NOT NULL AND b.parent_key IS NULL) AS orphans
    """
    try:
        row = db.run_select(sql)["rows"][0]
    except QueryError as e:
        # usually the two columns have types that can't be compared
        return Verdict(False, f"couldn't compare the columns: {str(e).splitlines()[0]}", sql)

    names = ["parent_rows", "parent_distinct", "child_rows", "child_distinct", "orphans"]
    stats = dict(zip(names, row))
    if stats["parent_rows"] == 0:
        return Verdict(False, f"{parent}.{parent_col} is empty", sql, stats)
    if stats["parent_distinct"] < stats["parent_rows"]:
        return Verdict(
            False, f"{parent}.{parent_col} isn't unique, so it can't be a key", sql, stats
        )
    if stats["child_rows"] == 0:
        return Verdict(False, f"{child}.{child_col} is null in every row", sql, stats)
    share = stats["orphans"] / stats["child_rows"]
    if share > MAX_ORPHAN_SHARE:
        return Verdict(
            False,
            f"{stats['orphans']} of {stats['child_rows']} values in {child}.{child_col} "
            f"({share:.0%}) don't exist in {parent}.{parent_col}",
            sql,
            stats,
        )
    return Verdict(True, "", sql, stats)


def check_issue(db, table, evidence_query):
    """Run the model's query again and make sure it points at real rows.

    The query has to return the primary key of the bad rows in its first
    columns. That's what makes a finding something you can act on, and it's
    what the scorer compares with the planted problems.
    """
    real_table = find_table(db, table)
    if real_table is None:
        return Verdict(False, f"no such table: {table}")
    try:
        result = db.run_select(evidence_query, limit=ALL_ROWS, cap=ALL_ROWS)
    except QueryError as e:
        return Verdict(False, f"the query failed: {str(e).splitlines()[0]}", evidence_query)
    if not result["rows"]:
        return Verdict(False, "the query returns no rows", evidence_query)

    pk = db.describe_table(real_table)["primary_key"]
    if not pk:
        # nothing to check the rows against
        keys = sorted({key(row) for row in result["rows"]}, key=repr)
        return Verdict(True, "", evidence_query, {"rows": len(keys)}, keys)
    if len(result["columns"]) < len(pk):
        return Verdict(
            False,
            f"the query must return {real_table}'s primary key ({', '.join(pk)}) first",
            evidence_query,
        )
    columns = ", ".join(quote(col) for col in pk)
    real = db.run_select(
        f"SELECT {columns} FROM {sql_name(db, real_table)}", limit=ALL_ROWS, cap=ALL_ROWS
    )
    real_keys = {key(row) for row in real["rows"]}
    keys = {key(row[: len(pk)]) for row in result["rows"]}
    unknown = keys - real_keys
    if unknown:
        return Verdict(
            False,
            f"the first column(s) must be {real_table}'s primary key ({', '.join(pk)}), "
            f"but {len(unknown)} of {len(keys)} returned keys aren't rows of {real_table}",
            evidence_query,
        )
    return Verdict(True, "", evidence_query, {"rows": len(keys)}, sorted(keys, key=repr))
