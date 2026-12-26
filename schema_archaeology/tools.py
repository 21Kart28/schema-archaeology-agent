"""The tools the model can call, and the notebook its findings go in.

TOOLS is what gets sent to the model: a name, a description and a JSON schema
for the arguments of each tool. The model never runs anything. It replies with
"call run_select with these arguments", and Toolbox.call does the work and
hands back text.

Four tools read the database (they're the ones in db.py). Two record claims,
and those go through verify.py before they're accepted. finish ends the run.
"""

import json
from datetime import date, datetime, time
from decimal import Decimal

from .db import Database, QueryError
from .verify import check_issue, check_relationship, resolve

MODEL_ROWS = 20  # rows shown to the model unless it asks for more
MAX_MODEL_ROWS = 100
MAX_CELL = 80  # long text columns would eat the context otherwise

ISSUE_KINDS = ["orphan", "duplicate", "bad_value", "mismatch", "other"]


def tool(name, description, properties, required):
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


TABLE = {"type": "string", "description": "Table name, as list_tables returns it"}
LIMIT = {"type": "integer", "description": f"Rows to return, at most {MAX_MODEL_ROWS}"}

READ_TOOLS = [
    tool("list_tables", "List every table and view in the database.", {}, []),
    tool(
        "describe_table",
        "Show a table's columns, types, primary key and declared foreign keys. "
        "Declared foreign keys are often missing in old databases.",
        {"table": TABLE},
        ["table"],
    ),
    tool(
        "sample_rows",
        "Show a few rows of a table.",
        {"table": TABLE, "limit": LIMIT},
        ["table"],
    ),
    tool(
        "run_select",
        "Run one read-only SELECT query. Results are cut to a few rows and long "
        "values are shortened, so use count(*), GROUP BY and WHERE to look at "
        "the whole table instead of reading rows. Queries time out after 5 seconds.",
        {"query": {"type": "string", "description": "A single SELECT statement"}, "limit": LIMIT},
        ["query"],
    ),
]

RECORD_TOOLS = [
    tool(
        "record_relationship",
        "Claim that a column refers to another table's key (a foreign key, declared "
        "or not). The harness checks the data itself: the target column must be "
        "unique and nearly every value of the source column must exist in it. "
        "Rejected claims come back with the reason.",
        {
            "from_column": {
                "type": "string",
                "description": "The referring column as table.column, like album.artist_id",
            },
            "to_column": {
                "type": "string",
                "description": "The key it refers to as table.column, like artist.artist_id",
            },
            "note": {"type": "string", "description": "What the relationship means, one line"},
        },
        ["from_column", "to_column"],
    ),
    tool(
        "record_issue",
        "Report rows where the data is broken. evidence_query is run again by the "
        "harness. It must return one row per bad row, with the primary key "
        "column(s) of `table` first. Report each problem once, on the table whose "
        "rows are wrong.",
        {
            "table": TABLE,
            "kind": {
                "type": "string",
                "enum": ISSUE_KINDS,
                "description": "orphan: points at a row that doesn't exist. duplicate: the "
                "same thing stored twice. bad_value: a value that can't be right. "
                "mismatch: values that contradict each other.",
            },
            "description": {"type": "string", "description": "What is wrong, one or two lines"},
            "evidence_query": {
                "type": "string",
                "description": "SELECT returning the primary key of every bad row",
            },
        },
        ["table", "kind", "description", "evidence_query"],
    ),
]

FINISH_TOOL = tool(
    "finish",
    "End the exploration. Call this once you've recorded everything you can back up.",
    {"summary": {"type": "string", "description": "What this database is, in a few lines"}},
    ["summary"],
)

TOOLS = READ_TOOLS + RECORD_TOOLS + [FINISH_TOOL]

# The agent_unverified system records claims without the check, to measure what
# the check is worth. The model has to be told the truth about that, so these
# two descriptions replace the ones above. The rules are the same.
UNCHECKED = {
    "record_relationship": "Claim that a column refers to another table's key (a foreign key, "
    "declared or not). The claim is stored as you make it, as long as both columns exist. Nothing "
    "else about it is checked, so check it yourself first: the target column must be unique and "
    "nearly every value of the source column must exist in it.",
    "record_issue": "Report rows where the data is broken. The report is stored as you make it, "
    "and nobody tells you if evidence_query fails. It must return one row per bad row, with the "
    "primary key column(s) of `table` first. Report each problem once, on the table whose rows "
    "are wrong.",
}
UNVERIFIED_TOOLS = [{**t, "description": UNCHECKED.get(t["name"], t["description"])}
                    for t in TOOLS]


def cell(value):
    """One value in a form json can write and the model can read cheaply."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (bytes, memoryview)):
        return f"<{len(bytes(value))} bytes>"
    text = str(value)
    return text if len(text) <= MAX_CELL else text[: MAX_CELL - 3] + "..."


def to_text(result):
    return json.dumps(result, default=str, ensure_ascii=False)


class Toolbox:
    """Runs tool calls against one database and collects what was found.

    report ends up in the format score.py reads: every query that was run, the
    accepted relationships and the accepted issues. Rejected claims are kept
    too, in their own list, because how often the verifier says no is worth
    knowing.

    With verify=False every claim is accepted, right or wrong. The check still
    runs, but only to note its verdict in the report. The model never sees it.
    """

    tools = TOOLS  # what the model may call. tools_v2.py has a longer list

    def __init__(self, db: Database, verify: bool = True):
        self.db = db
        self.verify = verify
        self.report: dict = {
            "queries": [],
            "relationships": [],
            "issues": [],
            "rejected": [],
            "summary": None,
        }
        self.finished = False

    def restore(self, report):
        """Put back the notebook of a run that goes on from a saved state."""
        self.report = report

    def call(self, name: str, args: dict) -> tuple[str, bool]:
        """Run one tool call. Returns (text for the model, whether it failed).

        Nothing in here may raise. A bad query or a made-up tool name is
        something the model can recover from, so it gets the error as text.
        """
        handler = getattr(self, f"_{name}", None)
        if handler is None or name not in [t["name"] for t in self.tools]:
            return f"error: no such tool: {name}", True
        try:
            return handler(**args)
        except QueryError as e:
            return f"error: {e}", True
        except TypeError as e:
            # missing or unexpected arguments
            return f"error: bad arguments for {name}: {e}", True
        except Exception as e:
            # a number where a name belongs, text the driver can't encode, a
            # value Python can't convert. One odd call shouldn't end a paid run.
            return f"error: {type(e).__name__}: {e}", True

    def log_query(self, sql):
        id_ = f"q{len(self.report['queries']) + 1}"
        self.report["queries"].append({"id": id_, "sql": sql})
        return id_

    def _list_tables(self):
        return to_text(self.db.list_tables()), False

    def _describe_table(self, table):
        return to_text(self.db.describe_table(table)), False

    def _sample_rows(self, table, limit=5):
        result = self.db.sample_rows(table, min(limit, MAX_MODEL_ROWS))
        return self._rows(result), False

    def _run_select(self, query, limit=MODEL_ROWS):
        result = self.db.run_select(query, min(limit, MAX_MODEL_ROWS))
        # only queries that ran are logged, so evidence can't cite a broken one
        self.log_query(query)
        return self._rows(result), False

    def _rows(self, result):
        return to_text(
            {
                "columns": result["columns"],
                "rows": [[cell(v) for v in row] for row in result["rows"]],
                "truncated": result["truncated"],
            }
        )

    def _record_relationship(self, from_column, to_column, note=""):
        verdict = check_relationship(self.db, from_column, to_column)
        if not verdict.ok and self.verify:
            self.report["rejected"].append(
                {"type": "relationship", "from": from_column, "to": to_column,
                 "reason": verdict.reason}
            )
            return f"rejected: {verdict.reason}", True

        # store the real names, whatever spelling the model used
        child, child_col = resolve(self.db, from_column)
        parent, parent_col = resolve(self.db, to_column)
        claim = {
            "from": f"{child}.{child_col}",
            "to": f"{parent}.{parent_col}",
            "note": note,
            "evidence": [self.log_query(verdict.sql)],
            "stats": verdict.stats,
        }
        same = [r for r in self.report["relationships"]
                if (r["from"], r["to"]) == (claim["from"], claim["to"])]
        if same:
            return "already recorded", False
        self.report["relationships"].append(claim)
        if not self.verify:
            return self._unchecked(claim, verdict)
        orphans = verdict.stats["orphans"]
        extra = f" {orphans} rows point at a missing parent." if orphans else ""
        return f"accepted.{extra}", False

    def _record_issue(self, table, kind, description, evidence_query):
        verdict = check_issue(self.db, table, evidence_query)
        if not verdict.ok and self.verify:
            self.report["rejected"].append(
                {"type": "issue", "table": table, "description": description,
                 "reason": verdict.reason}
            )
            return f"rejected: {verdict.reason}", True
        claim = {
            "table": table,
            "kind": kind,
            "description": description,
            "evidence": self.log_query(evidence_query),
            "rows": verdict.stats.get("rows"),
        }
        self.report["issues"].append(claim)
        if not self.verify:
            return self._unchecked(claim, verdict)
        return f"accepted, {verdict.stats['rows']} rows.", False

    def _unchecked(self, claim, verdict):
        if not verdict.ok:
            claim["would_reject"] = verdict.reason
        return "recorded, not checked.", False

    def _finish(self, summary):
        self.report["summary"] = summary
        self.finished = True
        return "done", False
