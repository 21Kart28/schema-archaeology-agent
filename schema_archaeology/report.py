"""Turn a run's findings into something a person can read.

render() takes the report dict (the one score.py reads) and writes Markdown:
a diagram of the relationships, a data dictionary, and every issue with the
query that proves it. GitHub draws the ```mermaid block as a diagram.
"""

import re

from .db import QueryError
from .verify import sql_name


def entity(name):
    """Mermaid only takes letters, digits and underscores in entity names."""
    return re.sub(r"\W", "_", name)


def diagram(report):
    lines = ["```mermaid", "erDiagram"]
    for rel in report["relationships"]:
        child, column = rel["from"].rsplit(".", 1)
        parent = rel["to"].rsplit(".", 1)[0]
        # many rows on the child side point at one row on the parent side
        lines.append(f'    {entity(child)} }}o--|| {entity(parent)} : "{column}"')
    return "\n".join(lines + ["```"])


def row_count(db, table):
    try:
        return db.run_select(f"SELECT count(*) FROM {sql_name(db, table)}")["rows"][0][0]
    except QueryError:
        return "?"


def render(report, db, title="Database report"):
    queries = {q["id"]: q["sql"] for q in report["queries"]}
    points_at = {rel["from"]: rel for rel in report["relationships"]}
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
            out.append(f"| `{rel['from']}` | `{rel['to']}` | {orphans} | {rel.get('note', '')} |")
    else:
        out.append("No relationships were confirmed.")

    out += ["", "## Data problems", ""]
    if not report["issues"]:
        out.append("No issues were confirmed.")
    for i, issue in enumerate(report["issues"], 1):
        out += [
            f"### {i}. `{issue['table']}`: {issue['description']}",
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
            rel = points_at.get(f"{info['name']}.{col['name']}")
            out.append(
                f"| `{col['name']}` | {col['type']} | "
                f"{'PK' if col['name'] in info['primary_key'] else ''} | "
                f"{'`' + rel['to'] + '`' if rel else ''} |"
            )
        out.append("")

    if report.get("rejected"):
        out += ["## Claims the verifier rejected", ""]
        for claim in report["rejected"]:
            what = (f"{claim['from']} -> {claim['to']}" if claim["type"] == "relationship"
                    else f"{claim['table']}: {claim['description']}")
            out.append(f"- {what}. _{claim['reason']}_")
        out.append("")
    return "\n".join(out) + "\n"
