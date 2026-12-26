"""Version 2 of the agent's tools (the system called agent_v2).

The runs of version 1 showed three things its tools couldn't do, and this adds
them. Everything else is version 1's, from tools.py:

- Every accepted claim gets an id, and retract_claim takes one back. A model
  that noticed its own mistake had no way to undo it.
- A relationship can have a condition, for a column that means different things
  in different rows.
- When a relationship is accepted, the answer names other keys the same values
  fit (rivals.py). It's information, the claim stands.
"""

from collections import Counter

from .rivals import Keys, find_rivals
from .tools import FINISH_TOOL, READ_TOOLS, RECORD_TOOLS, Toolbox, tool
from .verify import check_relationship, label, resolve

MAX_RIVALS = 5  # named in the answer. The report keeps them all

RELATIONSHIP, ISSUE = RECORD_TOOLS
RELATIONSHIP_V2 = tool(
    "record_relationship",
    RELATIONSHIP["description"] + " If the column means different things in different rows, "
    "make one claim per meaning and say in `when` which rows it is about.",
    {
        **RELATIONSHIP["input_schema"]["properties"],
        "when": {
            "type": "string",
            "description": "Only for a column that means different things in different rows: a SQL "
            "condition on the referring table's own columns. Say exhibit.source_id is a donor in "
            "some rows and a museum in others. Then the claim about donors has "
            "when = \"source_kind = 'donor'\". Only rows where it is true are checked.",
        },
    },
    ["from_column", "to_column"],
)
RETRACT_TOOL = tool(
    "retract_claim",
    "Take back a claim that was accepted, because you found out it is wrong.",
    {
        "id": {"type": "string", "description": "The id it was accepted with, like r3 or i2"},
        "reason": {"type": "string", "description": "What showed that it is wrong, one line"},
    },
    ["id", "reason"],
)
TOOLS_V2 = READ_TOOLS + [RELATIONSHIP_V2, ISSUE, RETRACT_TOOL, FINISH_TOOL]


class ToolboxV2(Toolbox):
    """Version 1's toolbox with ids, conditions, rivals and a way back."""

    tools = TOOLS_V2

    def __init__(self, db):
        super().__init__(db)
        self.report["retracted"] = []
        self.ids = Counter()
        self.keys = Keys(db)

    def next_id(self, letter):
        # counted apart from the lists, so the id of a retracted claim isn't used again
        self.ids[letter] += 1
        return f"{letter}{self.ids[letter]}"

    def restore(self, report):
        super().restore(report)
        # the counters go on after the highest id that was given out, taken back or not
        for claim in report["relationships"] + report["issues"] + report["retracted"]:
            letter, number = claim["id"][0], int(claim["id"][1:])
            self.ids[letter] = max(self.ids[letter], number)

    def _record_relationship(self, from_column, to_column, when="", note=""):
        when = (when or "").strip()
        condition = {"when": when} if when else {}
        verdict = check_relationship(self.db, from_column, to_column, when)
        if not verdict.ok:
            self.report["rejected"].append({"type": "relationship", "from": from_column,
                                            "to": to_column, **condition,
                                            "reason": verdict.reason})
            return f"rejected: {verdict.reason}", True

        child, child_col = resolve(self.db, from_column)
        parent, parent_col = resolve(self.db, to_column)
        claim = {"from": f"{child}.{child_col}", "to": f"{parent}.{parent_col}", **condition}
        for old in self.report["relationships"]:
            if (old["from"], old["to"], old.get("when", "")) == (claim["from"], claim["to"], when):
                return f"already recorded as {old['id']}", False
        others = [old for old in self.report["relationships"]
                  if old["from"] == claim["from"] and not (when and old.get("when"))]
        rivals, complete = find_rivals(self.keys, claim)
        claim = {
            "id": self.next_id("r"),
            **claim,
            "note": note,
            "evidence": [self.log_query(verdict.sql)],
            "stats": {**verdict.stats, "rivals": rivals, "all_compared": complete},
        }
        self.report["relationships"].append(claim)
        # The claim is repeated on purpose. A model that made 74 claims in one step
        # lost count of the ids and took back the wrong one.
        text = f"accepted as {claim['id']} ({label(claim)})."
        if others:
            also = " and ".join(f"{old['id']} ({label(old)})" for old in others)
            text += (f" But you also have {also}. "
                     "A column refers to one table, unless each claim has a condition. "
                     "Take the wrong one back.")
        return text + self.remarks(claim["stats"]), False

    def remarks(self, stats):
        """What the model should know about a relationship that passed."""
        text = ""
        if stats["orphans"]:
            text += f" {stats['orphans']} rows point at a missing parent."
        rivals = stats["rivals"]
        if rivals:
            named = ", ".join(rivals[:MAX_RIVALS])
            if len(rivals) > MAX_RIVALS:
                named = f"{len(rivals)} other keys, among them {named}"
            text += (f" But the same values also fit {named}. Fitting, or fitting better, proves "
                     "nothing by itself. Tell them apart with a query on the rows (dates, names, "
                     "amounts that must agree), and take the claim back if it turns out wrong.")
        if not stats["all_compared"]:
            text += " Not all tables were compared."
        return text

    def _record_issue(self, **args):
        text, failed = super()._record_issue(**args)
        if failed:
            return text, True
        claim = self.report["issues"][-1]
        claim["id"] = self.next_id("i")
        return f"accepted as {claim['id']}, {claim['rows']} rows.", False

    def _retract_claim(self, id, reason):
        for kind in ("relationships", "issues"):
            for claim in self.report[kind]:
                if claim["id"] == id:
                    self.report[kind].remove(claim)
                    self.report["retracted"].append(
                        {"type": kind.removesuffix("s"), **claim, "reason": reason})
                    what = (label(claim) if kind == "relationships"
                            else f"{claim['table']}: {claim['description']}")
                    return f"took back {id} ({what}).", False
        return f"error: there is no claim {id}", True
