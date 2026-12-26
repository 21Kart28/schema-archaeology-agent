"""Recorded runs, played back through today's loop and today's tools.

test_frozen.py guards the first request of a run: prompt, task and tool list. The
model reads far more than that: every tool result, every reason a claim was turned
down, the line that counts the steps. Here the model's side of a committed run is
played back (llm.ReplayLLM), and everything the loop sends is compared with what
was recorded. No model is called.

The second half cuts such a run with a limit and resumes it, to show that a
resumed run asks the model exactly what the uncut run asked.
"""

import hashlib
import json
from pathlib import Path

import pytest

from schema_archaeology import rivals
from schema_archaeology.agent import SYSTEM_V2, Limits, Trace, run_agent
from schema_archaeology.db import connect
from schema_archaeology.llm import ReplayLLM
from schema_archaeology.tools_v2 import TOOLS_V2, ToolboxV2

RESULTS = Path(__file__).resolve().parent.parent / "results"

# One run of the headline agent on each of its two databases, and one of version 2
# that takes two claims back. The hash is over every request of the played-back run.
# It was made at commit 517ef49, with the loop as it was before a run could be resumed.
SENT = {
    "heldout/agent@claude-opus-5-6/run1": "1a29d09f25f908cb",
    "merged/agent@claude-opus-5-6/run2": "a79c791fb4314c25",
    "fresh/agent_v2@claude-haiku-5-5/run3": "76bfc5e638712b2d",
}


def events(folder):
    return [json.loads(line) for line in (folder / "trace.jsonl").read_text("utf-8").splitlines()]


def play(db, folder, limits, skip=0, **more):
    """Run the loop with the model's side of the run in this folder."""
    # the recorded queries ran in time. A slower computer must not turn that into an error
    db.timeout = 60
    llm = ReplayLLM(folder / "trace.jsonl", skip)
    if folder.parent.name.startswith("agent_v2"):
        more.update(tools=TOOLS_V2, system=SYSTEM_V2, toolbox=ToolboxV2(db))
    return llm, run_agent(db, llm, limits, **more)


def as_saved(report):
    """A report as report.json holds it, without the one number that is never the same."""
    report = json.loads(json.dumps(report, default=str))
    del report["run"]["seconds"]
    return report


@pytest.fixture(autouse=True)
def all_the_time(monkeypatch):
    # version 2 reads the rival keys for 3 seconds a claim and says so if it wasn't enough
    monkeypatch.setattr(rivals, "SECONDS", 600)


@pytest.mark.parametrize("name", SENT)
def test_a_recorded_run_plays_back_as_it_was_recorded(name, request):
    folder = RESULTS / name
    recorded = events(folder)
    db = request.getfixturevalue(name.split("/")[0])
    trace = Trace()
    llm, run = play(db, folder, Limits(**recorded[0]["limits"]), trace=trace)

    # every tool result is the text the model was sent in the recorded run
    def results(events):
        return [e for e in events if e["type"] == "tool"]

    assert results(trace.events) == results(recorded)
    # so the notebook comes out the same, and with the recorded token counts the bill
    assert as_saved(run.report) == as_saved(json.loads((folder / "report.json").read_text("utf-8")))
    # and the rest of each request is the same too: prompt, tools, the steps that are left
    sent = json.dumps(llm.requests, sort_keys=True)
    assert hashlib.sha256(sent.encode()).hexdigest()[:16] == SENT[name]


@pytest.mark.parametrize("name, usd, claims_at_the_cut", [
    # Opus records late: at half of its $1.52 the notebook is still empty
    ("merged/agent@claude-opus-5-6/run2", 0.76, 0),
    # cut after it took two claims back, so the ids have to go on where they were
    ("fresh/agent_v2@claude-haiku-5-5/run3", 0.031, 49),
])
def test_a_cut_run_that_is_resumed_asks_what_the_uncut_run_asked(name, usd, claims_at_the_cut,
                                                                request, tmp_path):
    folder = RESULTS / name
    limits = events(folder)[0]["limits"]
    path = request.getfixturevalue(name.split("/")[0] + "_path")
    state = tmp_path / "state.json"

    def play_part(limits, **more):
        # each part as its own process would run it: a new connection, model and toolbox
        db = connect(path)
        llm, run = play(db, folder, Limits(**limits), **more)
        db.close()
        return llm, run

    whole, uncut = play_part(limits)
    first, cut = play_part(limits | {"usd": usd}, state=state)
    assert cut.stopped == "usd" and cut.steps < uncut.steps
    assert len(cut.report["relationships"] + cut.report["issues"]) == claims_at_the_cut
    second, resumed = play_part(limits, skip=cut.steps, state=state)

    assert first.requests + second.requests == whole.requests
    assert as_saved(resumed.report) == as_saved(uncut.report)
    assert (resumed.steps, resumed.usage, resumed.usd) == (uncut.steps, uncut.usage, uncut.usd)
    assert resumed.stopped == "finish" and not state.exists()
