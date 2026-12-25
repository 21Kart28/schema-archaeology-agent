"""What a system sends to the model must not change once it has results."""

import hashlib
import json

import pytest

from schema_archaeology.agent import Limits, Trace
from schema_archaeology.evaluate import run_system
from schema_archaeology.llm import FakeLLM

# made with the code that produced the results in results/, before version 2 was added
SENT = {
    "agent": "cc2ac9d5a8e0d42e",
    "agent_unverified": "055aa012ab4a4b00",
    "hybrid": "fa53869ee1dc926b",
    "single_shot": "76f7aabe8bb2815b",
    # frozen after its development run on merged, before any other database
    "agent_v2": "9c0ce1db9ff8feb5",
    # version 1 and one more paragraph, frozen before its first run
    "agent_notes": "01f89986d3b96486",
}


@pytest.mark.parametrize("system", SENT)
def test_the_prompt_and_the_tools_are_the_ones_that_were_measured(heldout, system):
    llm = FakeLLM([[("finish", {"summary": ""})]])
    run_system(system, heldout, llm, Trace(), Limits())
    sent = json.dumps(llm.requests[0], sort_keys=True)
    assert hashlib.sha256(sent.encode()).hexdigest()[:16] == SENT[system]
