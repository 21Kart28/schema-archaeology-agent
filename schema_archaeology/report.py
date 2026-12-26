"""Turn a run's findings into something a person can read.

render() takes the report dict (the one score.py reads) and writes Markdown:
a diagram of the relationships, a data dictionary, and every issue with the
query that proves it. GitHub draws the ```mermaid block as a diagram.
"""

import re
from collections import defaultdict

from .db import Database, QueryError
from .verify import sql_name


def entity(name):
    """Mermaid only takes letters, digits and underscores in entity names."""
    return re.sub(r"\W", "_", name)


def flat(text):
    """On one line. A line break would end a heading, a list item or a table's row."""
    return " ".join(str(text).split())


def cell(text):
    """For a table, where a | would end the cell too."""
    return flat(text).replace("|", "\\|")


def condition(rel):
    """The rows a relationship holds for. Empty if it's all of them."""
    return f" when {flat(rel['when'])}" if rel.get("when") else ""


def points_to(rel):
    when = condition(rel).removeprefix(" when ")
    return f"`{rel['to']}`" + (f" when `{when}`" if when else "")


def diagram(report):
    lines = ["```mermaid", "erDiagram"]
    for rel in report["relationships"]:
        child, column = rel["from"].rsplit(".", 1)
        parent = rel["to"].rsplit(".", 1)[0]
        # many rows on the child side point at one row on the parent side
        text = (column + condition(rel)).replace('"', "'")
        lines.append(f'    {entity(child)} }}o--|| {entity(parent)} : "{text}"')
    return "\n".join(lines + ["```"])


def row_count(db, table):
    try:
        return db.run_select(f"SELECT count(*) FROM {sql_name(db, table)}")["rows"][0][0]
    except QueryError:
        return "?"


def render(report: dict, db: Database, title: str = "Database report") -> str:
    queries = {q["id"]: q["sql"] for q in report["queries"]}
    points_at = defaultdict(list)
    for rel in report["relationships"]:
        points_at[rel["from"]].append(points_to(rel))
    out = [f"# {title}", ""]
    if report.get("summary"):
        out += [report["summary"], ""]
    run = report.get("run")
    if run:
        out += [f"_{run['model']}, {run['steps']} steps, {len(queries)} queries, "
                f"about ${run['usd']:.2f}. Stopped on: {run['stopped']}._", ""]

    out += ["## How the tables relate", ""]
    if report["relationships"]:
        out += [diagram(report), "", "| Column | Refers to | Orphans | Note |", "|---|---|---|---|"]
        for rel in report["relationships"]:
            orphans = rel.get("stats", {}).get("orphans", "")
            out.append(f"| `{cell(rel['from'])}` | {cell(points_to(rel))} | {orphans} | "
                       f"{cell(rel.get('note', ''))} |")
    else:
        out.append("No relationships were confirmed.")

    out += ["", "## Data problems", ""]
    if not report["issues"]:
        out.append("No issues were confirmed.")
    for i, issue in enumerate(report["issues"], 1):
        out += [
            f"### {i}. `{issue['table']}`: {flat(issue['description'])}",
            "",
            f"{issue.get('kind', 'issue')}, {issue.get('rows', '?')} rows. Re-run this to see them:",
            "",
            "```sql",
            queries.get(issue["evidence"], "").strip(),
            "```",
            "",
        ]

    out += ["## Tables", ""]
    for table in db.list_tables():
        if table["type"] != "table":
            continue
        info = db.describe_table(table["name"])
        out += [f"### `{info['name']}` ({row_count(db, info['name'])} rows)", "",
                "| Column | Type | Key | Refers to |", "|---|---|---|---|"]
        for col in info["columns"]:
            # nothing in the report can be about such a column, so say why
            withheld = ", not readable by this role" * (col["name"] in info.get("not_readable", []))
            out.append(
                f"| `{cell(col['name'])}` | {cell(col['type'])}{withheld} | "
                f"{'PK' if col['name'] in info['primary_key'] else ''} | "
                f"{cell(', '.join(points_at[info['name'] + '.' + col['name']]))} |"
            )
        out.append("")

    for name, title in [("rejected", "Claims the verifier rejected"),
                        ("retracted", "Claims the agent took back")]:
        if not report.get(name):
            continue
        out += [f"## {title}", ""]
        for claim in report[name]:
            what = (f"{claim['from']} -> {claim['to']}{condition(claim)}"
                    if claim["type"] == "relationship"
                    else f"{claim['table']}: {claim['description']}")
            out.append(f"- {flat(what)}. _{flat(claim['reason'])}_")
        out.append("")
    return "\n".join(out) + "\n"
