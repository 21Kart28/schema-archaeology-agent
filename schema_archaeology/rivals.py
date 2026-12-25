"""Which other keys would a column's values fit just as well?

When every table numbers its rows from 1, a customer number also "exists" in
the table of products. The verifier can't tell which one is meant, but it can
say that there's a choice. This finds the other keys that pass the same test
as the claim: at most 5% of the rows point at nothing.

Comparing in SQL would be one query per key and claim. Instead every key's
values are read once and kept as Python sets, and a claim is checked against
all of them in memory. Values of different types never match here, so a number
stored as text isn't found.
"""

import time

from .db import QueryError, quote
from .verify import ALL_ROWS, MAX_ORPHAN_SHARE, sql_name

SECONDS = 3  # reading time per claim. What's left is read with the next claim
FIRST_ROWS = 1000


def is_unique(values):
    """No value twice. Nulls don't count, the verifier's own test ignores them too."""
    values = [v for v in values if v is not None]
    try:
        return len(values) > 0 and len(set(values)) == len(values)
    except TypeError:  # lists and json from postgres can't go in a set
        return False


class Keys:
    """The values of every column that could be a key, as {"table.column": set}."""

    def __init__(self, db):
        self.db = db
        self.values = {}
        self.to_read = [t["name"] for t in db.list_tables() if t["type"] == "table"]
        self.unreadable = []

    def read(self):
        """Read tables until all are done or the time is up. True if all could be read."""
        deadline = time.monotonic() + SECONDS
        while self.to_read and time.monotonic() < deadline:
            table = self.to_read.pop(0)
            try:
                self.read_table(table)
            except QueryError:  # took too long
                self.unreadable.append(table)
        return not self.to_read and not self.unreadable

    def read_table(self, table):
        name = sql_name(self.db, table)
        first = self.db.run_select(f"SELECT * FROM {name}", FIRST_ROWS, FIRST_ROWS)
        for column, values in zip(first["columns"], zip(*first["rows"])):
            # nearly every column that isn't a key repeats a value early on
            if any(v is not None for v in values) and not is_unique(values):
                continue
            result = self.db.run_select(
                f"SELECT {quote(column)} FROM {name} WHERE {quote(column)} IS NOT NULL",
                ALL_ROWS, ALL_ROWS)
            values = [v for (v,) in result["rows"]]
            if result["truncated"]:
                self.unreadable.append(f"{table}.{column}")
            elif is_unique(values):
                self.values[f"{table}.{column}"] = set(values)


def find_rivals(keys, claim):
    """The other keys the claim's values fit, smallest first, and whether all were compared.

    The smallest key says the most, one with thousands of values fits nearly any
    small number. Rows that point at nothing don't push a key down the list: the
    table a column really refers to is often the one with a few deleted rows.
    """
    complete = keys.read()
    table, column = claim["from"].rsplit(".", 1)
    c, only = quote(column), f"AND ({claim['when']})" if claim.get("when") else ""
    try:
        rows = keys.db.run_select(
            f"SELECT {c}, count(*) FROM {sql_name(keys.db, table)} "
            f"WHERE {c} IS NOT NULL {only} GROUP BY {c}", ALL_ROWS, ALL_ROWS)["rows"]
    except QueryError:  # took too long
        return [], False
    total = sum(count for _, count in rows)
    fits = []
    for name, values in keys.values.items():
        if name in (claim["from"], claim["to"]):
            continue
        orphans = sum(count for value, count in rows if value not in values)
        if orphans <= MAX_ORPHAN_SHARE * total:
            fits.append((len(values), orphans, name))
    return [name for _, _, name in sorted(fits)], complete
