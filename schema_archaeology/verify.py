"""Checks the harness runs on every claim before it's accepted.

When the model says "album.artist_id points at artist.artist_id" the harness
doesn't look at what the model saw, it runs its own query here. When it reports
bad rows, its query is run again and the rows it returns have to be real rows
of that table. That shows that the rows exist, not that anything is wrong with
them: for the second part the model's word is all there is. A table without a
declared primary key has nothing to compare the rows with, so any query that
returns something passes.

Both checks return a Verdict. If ok is False, reason goes back to the model so
it can fix the claim or drop it.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from .db import Database, PostgresDB, QueryError, quote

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


def label(claim):
    """A relationship claim on one line: orders.customer_id -> customer.id when ..."""
    when = f" when {claim['when']}" if claim.get("when") else ""
    return f"{claim['from']} -> {claim['to']}{when}"


def key(row):
    """Row values in a form that compares equal across drivers and JSON."""
    return tuple(
        int(v) if isinstance(v, Decimal) and v == v.to_integral_value() else v for v in row
    )


# 'text' or "a name", with the quote doubled if it's part of it
QUOTED = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*\"""")

NOT_A_CONDITION = [
    (r";|--|/\*|\$\w*\$", "it can't hold a semicolon, a comment or a $$ quote"),
    (r"['\"]", "a quote isn't closed"),
    # postgres: these run a query that they get as text
    (r"\w+_to_xml", "it can't call a function that runs a query"),
    # SQLite reads x IN orders as a subquery too
    (r"\b(select|values|table)\b|\bin\b\s*[^\s(]",
     "it can only use the columns of its own row, not a subquery"),
]


def check_condition(db, table, when):
    """Raise QueryError unless `when` is a yes-or-no question about one row of table.

    It gets pasted between the brackets of WHERE (...), so it must not be able to
    close them, or hide what follows. The database is safe anyway, the connection
    is read-only. This is about counting the rows the report says were counted.
    """
    if "\\" in when:  # in postgres E'\\'' is a quote, and QUOTED doesn't know that
        raise QueryError("the condition doesn't work: it can't hold a backslash")
    bare = QUOTED.sub("0", when)  # quoted text can hold anything
    for pattern, problem in NOT_A_CONDITION:
        if re.search(pattern, bare, re.IGNORECASE):
            raise QueryError(f"the condition doesn't work: {problem}")
    depth = 0
    for char in bare:
        depth += (char == "(") - (char == ")")
        if depth < 0:
            break
    if depth != 0:
        raise QueryError("the condition doesn't work: its brackets don't match")

    # SQLite takes "S" for the text 'S' if there's no such column. Postgres doesn't.
    known = [clean(c["name"]) for c in db.describe_table(table)["columns"]]
    known += clean(table).split(".")
    for quoted in QUOTED.findall(when):
        if quoted[0] == '"' and clean(quoted) not in known:
            raise QueryError(f"the condition doesn't work: {table} has no column {quoted}. "
                             "Text goes in single quotes")

    # Postgres refuses to compare anything but a yes or no with 1 = 1. SQLite has
    # no booleans, there a yes is 1 and a no is 0, and other values get counted.
    try:
        other = db.run_select(f"SELECT count(*) FROM {sql_name(db, table)} "
                              f"WHERE ({when}) != (1 = 1) AND ({when}) != (1 = 0)")["rows"][0][0]
    except QueryError as e:
        raise QueryError(f"the condition doesn't work: {str(e).splitlines()[0]}") from e
    if other:
        raise QueryError("the condition doesn't work: it isn't true or false")


def uses(when, column):
    """Is the column named in the condition, with or without quotes?"""
    quoted = [clean(q) for q in QUOTED.findall(when) if q[0] == '"']
    bare = QUOTED.sub("0", when).lower()
    return clean(column) in quoted or re.search(rf"\b{re.escape(clean(column))}\b", bare)


def check_relationship(db: Database, from_: str, to: str, when: str = "") -> Verdict:
    """Does every value in the child column exist in the parent column?

    from_ is the child ('album.artist_id'), to is the parent it points at
    ('artist.artist_id'). Three things have to hold:

    1. the parent column is unique, otherwise it can't identify a row
    2. the child column has some values, an all-null column proves nothing
    3. at most 5% of the child rows point at a parent that doesn't exist

    when is for a column that means different things in different rows. It's a
    SQL condition on the child table, and only rows where it's true are looked at.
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
    chosen_rows = ""
    if when:
        try:
            check_condition(db, child, when)
        except QueryError as e:
            return Verdict(False, str(e))
        if uses(when, child_col):
            # MREF -> CUSMAS.CUS holds when MREF <= 60, whatever MREF means
            return Verdict(False, f"the condition can't be about {child}.{child_col} itself. "
                                  "Say in which rows it has this meaning with another column")
        chosen_rows = f"WITH chosen_rows AS (SELECT * FROM {c} WHERE ({when}))"
        c = "chosen_rows"
    # Orphans are the child rows a left join finds no parent for. NOT IN would be
    # wrong: a single NULL in the parent column and it never finds any. NOT EXISTS
    # is right but slow: without an index SQLite reads the whole parent table once
    # per child row, and on 50,000 x 86,000 rows that ran into the time limit and
    # turned true relationships away. For the join it builds an index first.
    sql = chosen_rows + f"""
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
        if when:
            return Verdict(False, f"no row with a value in {child}.{child_col} meets the condition",
                           sql, stats)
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
    if when:
        # or "1 = 1" would turn a claim about every row into a conditional one
        filled = db.run_select(f"SELECT count({cc}) FROM {sql_name(db, child)}")["rows"][0][0]
        if filled == stats["child_rows"]:
            return Verdict(False, f"the condition is true for every row with a value in "
                                  f"{child}.{child_col}, so make the claim without it", sql, stats)
    return Verdict(True, "", sql, stats)


def check_issue(db: Database, table: str, evidence_query: str) -> Verdict:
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
        rows = sorted({key(row) for row in result["rows"]}, key=repr)
        return Verdict(True, "", evidence_query, {"rows": len(rows)}, rows)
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
