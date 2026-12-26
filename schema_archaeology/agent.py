"""The agent loop.

An "agent" here is nothing more than this loop:

    1. send the model the conversation so far and the list of tools
    2. the model answers with tool calls ("run this query")
    3. run them, add the results to the conversation
    4. go back to 1, until the model calls finish or a budget runs out

The model never touches the database. It only ever produces text and tool
calls, and this file decides what actually happens.
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from .db import Database
from .llm import LLM, cost
from .tools import TOOLS, Toolbox

# Shared with the one-call baseline in baselines.py, so that comparing the two
# compares the loop and not the wording. It names the general kinds of problem
# and gives no examples, because examples would be hints at what was planted.
WHAT_COUNTS = """\
An issue is a set of rows that are wrong: they point at something that isn't \
there, repeat something already stored, hold a value that can't be right, or \
contradict other data. Report one issue per problem, on the table whose rows \
are wrong, with a query that returns exactly the bad rows."""

SYSTEM = f"""\
You are exploring a database nobody documented. Work out how its tables relate \
and where its data is broken, and back every claim with the data.

You have read-only tools to look around, and two tools to record what you find:
- record_relationship for every column that refers to another table's key. \
Declared foreign keys are usually missing, so find them from the data. Column \
names can be misleading or meaningless. Check the values.
- record_issue for every problem in the data.

{WHAT_COUNTS}

Nothing you say in prose counts. Only recorded claims do, and the harness \
re-checks each one against the database and rejects what doesn't hold. A wrong \
claim is worse than a missing one, so don't record guesses. If a claim is \
rejected, read the reason, then fix it or drop it.

Be thorough about relationships: go through every table and every column that \
could be a reference. For issues, look at each table's value ranges, null \
counts, duplicates and cross-column and cross-table consistency instead of \
reading sample rows.

You have a limited number of steps. You can call several tools in one step. \
When you've recorded everything you can back up, call finish."""

# For the agent_unverified system. The same prompt, except for the parts that
# promise a check it doesn't get.
SYSTEM_UNVERIFIED = SYSTEM.replace(
    "Only recorded claims do, and the harness re-checks each one against the database and "
    "rejects what doesn't hold. A wrong claim is worse than a missing one, so don't record "
    "guesses. If a claim is rejected, read the reason, then fix it or drop it.",
    "Only recorded claims do. They are stored as you make them, and nothing checks them for "
    "you. A wrong claim is worse than a missing one, so don't record guesses.")

# For the agent_v2 system: the same prompt, plus what its three new tools are for.
LAST_RULE = "If a claim is rejected, read the reason, then fix it or drop it."
SYSTEM_V2 = SYSTEM.replace(LAST_RULE, f"""\
{LAST_RULE}

An accepted claim can still be wrong, because the harness only checks that the \
values fit. When it says that they fit other keys too, find out from the rows which \
one is meant. If a claim turns out wrong, take it back with retract_claim. If a \
column means different things in different rows, make one claim per meaning and \
give each its condition in `when`.""")

# For the agent_notes system: the same prompt, plus this paragraph.
THOROUGH = "Be thorough about relationships:"
SYSTEM_NOTES = SYSTEM.replace(THOROUGH, f"""\
First read what the database says about itself. Look for tables of notes, codes, \
settings or comments and read them in full. A row that breaks a rule written there \
is an issue, and a reason written there can explain a row that only looks wrong.

{THOROUGH}""")

TASK = "Explore this database. Start with list_tables."


@dataclass
class Limits:
    steps: int = 60  # model calls
    # Input and output, summed over the run. Every step sends the conversation
    # again and cached input counts too, so a long run adds up to millions.
    tokens: int = 10_000_000
    seconds: int = 3600
    usd: float = 5.0


@dataclass
class Run:
    report: dict
    stopped: str  # finish, end_turn, error, a limit's name, or a stop reason
    steps: int = 0
    usage: dict = field(default_factory=dict)
    usd: float = 0.0
    seconds: float = 0.0


class Trace:
    """Appends one JSON line per event, so a run can be replayed later."""

    def __init__(self, path=None, append=False):
        self.file = None
        self.events = []
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            # broken unicode from the model is written as \ud800 instead of raising
            self.file = open(path, "a" if append else "w", encoding="utf-8",
                             errors="backslashreplace")

    def add(self, **event):
        self.events.append(event)
        if self.file:
            self.file.write(json.dumps(event, default=str, ensure_ascii=False) + "\n")
            self.file.flush()

    def close(self):
        if self.file:
            self.file.close()


def over_budget(limits, steps, usage, usd, started):
    """The name of the first limit that's been hit, or None."""
    if steps >= limits.steps:
        return "steps"
    if sum(usage.values()) >= limits.tokens:
        return "tokens"
    if time.monotonic() - started >= limits.seconds:
        return "seconds"
    if usd >= limits.usd:
        return "usd"
    return None


class CantResume(Exception):
    pass


def plain(content):
    """A message's content in a form that JSON can hold.

    The model's replies are kept as the SDK's own objects (see llm.py). to_dict()
    gives the dict the SDK itself sends for one, without the fields the API never
    set. model_dump() fills those in as null, and then the request built from a
    saved conversation isn't the one the live run would have made.
    """
    if isinstance(content, str):
        return content
    return [block.to_dict() if hasattr(block, "to_dict") else block for block in content]


def save_state(path, **state):
    """Write down where the run stands, so that another process can go on from there.

    First into a second file, which then takes the place of the first. A crash while
    writing leaves the last whole state. The file holds every row the model has seen,
    like the trace.
    """
    state["messages"] = [{"role": m["role"], "content": plain(m["content"])}
                         for m in state["messages"]]
    spare = Path(f"{path}.tmp")
    spare.write_text(json.dumps(state, default=str), "utf-8")
    spare.replace(path)


def load_state(path, agent):
    """Read it back, for a run that goes on with the same model, prompt and tools."""
    saved = json.loads(Path(path).read_text("utf-8"))
    if saved["agent"] != agent:
        raise CantResume("this run was started with another model, prompt or set of tools")
    return saved


def run_agent(db: Database, llm: LLM, limits: Limits | None = None, trace: Trace | None = None,
              hints: str | None = None, tools: list[dict] = TOOLS, task: str = TASK,
              system: str = SYSTEM, one_shot: bool = False, verify: bool = True,
              toolbox: Toolbox | None = None, state: str | Path | None = None) -> Run:
    """Explore db with llm and return what it found.

    hints is extra text for the first message (the hybrid system passes the
    profiler's output). one_shot stops after the first response, which is how
    the single-prompt baseline runs through the same code as the agent.
    verify=False accepts every claim unchecked. toolbox is for agent_v2, which
    has its own.

    state is the path of a file. The run writes where it stands into it after
    every step, and removes it when the model calls finish. If the file is
    there at the start, the run goes on from it instead of starting again, and
    the limits count for both parts together. Only `explore` passes it. The
    benchmark's runs are never resumed.
    """
    limits = limits or Limits()
    trace = trace or Trace()
    box = toolbox or Toolbox(db, verify)
    started = time.monotonic()
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    usd = 0.0
    steps = 0

    # The whole conversation. It only ever grows: the model's messages and the
    # tool results are appended, nothing is edited. The API is stateless, so
    # all of it is sent again on every step.
    messages: list[dict] = [
        {"role": "user", "content": task + (f"\n\n{hints}" if hints else "")}]
    agent = {"model": llm.model, "system": system, "tools": tools}
    if state and Path(state).exists():
        # Go on where an earlier process stopped. The conversation, the notebook and
        # the bill are as they were after its last whole step.
        saved = load_state(state, agent)
        messages, usage, usd, steps = (saved[k] for k in ("messages", "usage", "usd", "steps"))
        box.restore(saved["report"])
        started -= saved["seconds"]
        trace.add(type="resume", step=steps, limits=limits.__dict__)
    else:
        trace.add(type="start", model=llm.model, task=messages[0]["content"],
                  limits=limits.__dict__)

    while True:
        stopped = over_budget(limits, steps, usage, usd, started)
        if stopped:
            break

        try:
            reply = llm.complete(system, messages, tools)
        except Exception as e:
            # The SDK already retried. Stop here, but keep the findings and the
            # money spent so far on the books.
            trace.add(type="error", step=steps + 1, error=f"{type(e).__name__}: {e}")
            stopped = "error"
            break
        steps += 1
        for name, count in reply.usage.items():
            usage[name] = usage.get(name, 0) + count
        usd += cost(llm.model, reply.usage)
        trace.add(type="model", step=steps, thinking=reply.thinking, text=reply.text,
                  calls=reply.tool_calls, stop_reason=reply.stop_reason, usage=reply.usage,
                  seconds=round(reply.seconds, 2), usd=round(usd, 4))

        # Tool calls only count when the model stopped in order to make them.
        # After max_tokens or a refusal a call can be cut off half-written.
        if reply.stop_reason != "tool_use":
            stopped = reply.stop_reason
            break

        messages.append({"role": "assistant", "content": reply.content})
        results = []
        for call in reply.tool_calls:
            text, failed = box.call(call["name"], call["input"])
            trace.add(type="tool", step=steps, id=call["id"], name=call["name"],
                      input=call["input"], result=text, error=failed)
            results.append(
                {"type": "tool_result", "tool_use_id": call["id"], "content": text,
                 "is_error": failed}
            )
        # all the results of one step go back together in a single message
        left = limits.steps - steps
        results.append({"type": "text", "text": f"[{left} steps left]"})
        messages.append({"role": "user", "content": results})

        if box.finished:
            stopped = "finish"
            break
        if one_shot:
            stopped = "one_shot"
            break
        if state:
            # only here, after a whole step. A reply without its results can't be sent again
            save_state(state, agent=agent, messages=messages, report=box.report, usage=usage,
                       usd=usd, steps=steps, seconds=time.monotonic() - started)

    if state and stopped == "finish":
        Path(state).unlink(missing_ok=True)  # the run is done, there is nothing to go on from

    seconds = time.monotonic() - started
    box.report["run"] = {
        "model": llm.model,
        "stopped": stopped,
        "steps": steps,
        "usage": usage,
        "usd": round(usd, 4),
        "seconds": round(seconds, 1),
    }
    trace.add(type="end", **box.report["run"])
    trace.close()
    return Run(box.report, stopped, steps, usage, usd, seconds)
