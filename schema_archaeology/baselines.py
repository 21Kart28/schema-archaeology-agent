"""The systems the agent is compared with.

Every one of them makes its claims through the same record tools as the agent,
so the verifier treats them all alike and the scores can be compared.

name_heuristic  no LLM. Guesses relationships from column names alone.
profiler        no LLM. Measures the data, ignores names. Lives in profiler.py.
names_only      one LLM call that sees only the table names. Whatever it gets
                right, it got from memory, not from the database.
single_shot     one LLM call that sees every table's columns and a few rows,
                but can't run queries.
"""

from .agent import WHAT_COUNTS, Limits, run_agent
from .tools import FINISH_TOOL, RECORD_TOOLS, Toolbox, to_text, cell
from .verify import clean

ONE_CALL = f"""\
You are documenting a database you can't query. You get one reply. In it, \
call record_relationship for every column that refers to another table's key \
and record_issue for every data problem you can write a query for, then call \
finish. Make all the calls in this one reply. The harness checks each claim \
against the real data, and wrong claims count against you.

{WHAT_COUNTS}"""


def squash(name):
    return clean(name).replace("_", "")


def run_name_heuristic(db):
    """customer_id in any table points at the customer table. That's all."""
    box = Toolbox(db)
    tables = [t["name"] for t in db.list_tables() if t["type"] == "table"]
    described = {table: db.describe_table(table) for table in tables}
    keys = {t: info["primary_key"][0] for t, info in described.items()
            if len(info["primary_key"]) == 1}
    for table, info in described.items():
        for col in info["columns"]:
            for parent, key in keys.items():
                if parent == table and col["name"] == key:
                    continue
                name = squash(col["name"])
                # same name as the other table's key, or its table name + id
                if name == squash(key) or name == squash(parent) + "id":
                    box.call("record_relationship", {
                        "from_column": f"{table}.{col['name']}",
                        "to_column": f"{parent}.{key}",
                    })
    return box.report


def names_only_prompt(db):
    names = [t["name"] for t in db.list_tables() if t["type"] == "table"]
    return (
        "These are the tables of a database. You can't see anything else. From what "
        "you know, record the relationships between them.\n\n" + "\n".join(names)
    )


def single_shot_prompt(db, rows=5):
    parts = ["Here is every table with its columns and a few rows."]
    for table in db.list_tables():
        if table["type"] != "table":
            continue
        info = db.describe_table(table["name"])
        sample = db.sample_rows(table["name"], rows)
        parts.append(to_text({
            "table": info["name"],
            "columns": info["columns"],
            "primary_key": info["primary_key"],
            "sample_columns": sample["columns"],
            "sample_rows": [[cell(v) for v in row] for row in sample["rows"]],
        }))
    return "\n\n".join(parts)


def run_one_call(db, llm, prompt, trace=None, limits=None):
    """One model call with only the record tools, then stop."""
    return run_agent(
        db, llm, limits=limits or Limits(steps=1), trace=trace, task=prompt,
        system=ONE_CALL, tools=RECORD_TOOLS + [FINISH_TOOL], one_shot=True,
    )
