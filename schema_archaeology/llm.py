"""The only file that talks to a model.

The agent loop needs one thing: complete(system, messages, tools) -> Reply.
ClaudeLLM does that with the Anthropic API. FakeLLM does it by replaying a
list of tool calls written down in advance, so the loop can be tested with no
network, no key and no cost. ReplayLLM does it with the model's side of a run
that was recorded.
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

DEFAULT_MODEL = "claude-opus-5-6"

# Dollars per million tokens: (input, output, cached input read).
# Anthropic's list prices in December 2026. Costs printed from these are estimates:
# check https://platform.claude.com/docs/en/about-claude/pricing and the
# Console's usage page before quoting one. Cache writes cost 1.25x input.
PRICES = {
    "claude-opus-5-6": (4.00, 20.00, 0.20),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
CACHE_WRITE = 1.25
# Haiku costs five times as much once the prompt is longer than this.
LONG_PROMPT = {"claude-haiku-5-5": (100_000, 5)}


@dataclass
class Reply:
    """One response from the model, in the shape the loop needs.

    content is the assistant message exactly as it has to be sent back on the
    next request. tool_calls is the same information pulled out for the loop:
    a list of {"id", "name", "input"}.
    """

    content: list
    tool_calls: list
    text: str
    stop_reason: str
    usage: dict = field(default_factory=dict)
    seconds: float = 0.0
    thinking: str = ""  # the API's summary of the model's reasoning, for the trace


class LLM(Protocol):
    """What the agent loop asks of a model. The three classes below all fit."""

    model: str

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> Reply: ...


def cost(model, usage):
    """Estimated dollars for one response's token usage."""
    if model not in PRICES:
        return 0.0
    price_in, price_out, price_read = PRICES[model]
    prompt = sum(usage.get(k, 0) for k in ("input", "cache_read", "cache_write"))
    limit, factor = LONG_PROMPT.get(model, (float("inf"), 1))
    return (factor if prompt > limit else 1) * (
        usage.get("input", 0) * price_in
        + usage.get("cache_write", 0) * price_in * CACHE_WRITE
        + usage.get("cache_read", 0) * price_read
        + usage.get("output", 0) * price_out
    ) / 1_000_000


class ClaudeLLM:
    def __init__(self, model=DEFAULT_MODEL, effort="medium", max_tokens=32000):
        if model not in PRICES:
            # it would count as free, and no spending limit would ever stop it
            raise ValueError(f"no price for {model} in llm.py, so its cost can't be capped")

        # imported here so the tests and the no-LLM baselines don't need the SDK
        import anthropic

        # reads ANTHROPIC_API_KEY (or an `ant auth login` profile) by itself,
        # and retries rate limits and server errors twice before giving up
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

    def complete(self, system, messages, tools):
        start = time.monotonic()
        # Streamed only because the SDK refuses long answers any other way. The
        # loop still gets one complete message.
        with self.client.messages.stream(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=messages,
            tools=tools,
            output_config={"effort": self.effort},
            # these models always think first. "summarized" sends back a short
            # version of it, which goes in the trace so a run can be understood
            thinking={"type": "adaptive", "display": "summarized"},
            # Every request repeats the whole conversation so far. This marks
            # the end of it as cacheable, so the next request pays a
            # tenth of the price or less for the part it has in common with this one.
            cache_control={"type": "ephemeral"},
        ) as stream:
            response = stream.get_final_message()
        u = response.usage
        return Reply(
            # The SDK's own objects go back as they came. They can include
            # thinking blocks, which the API wants returned unchanged.
            content=response.content,
            tool_calls=[
                {"id": b.id, "name": b.name, "input": b.input}
                for b in response.content
                if b.type == "tool_use"
            ],
            text="".join(b.text for b in response.content if b.type == "text"),
            # tool_use, end_turn, max_tokens or refusal. No fallback model is
            # set for refusals on purpose: a run that silently switched models
            # would spoil a comparison between models.
            stop_reason=response.stop_reason,
            usage={
                "input": u.input_tokens,
                "output": u.output_tokens,
                "cache_read": u.cache_read_input_tokens or 0,
                "cache_write": u.cache_creation_input_tokens or 0,
            },
            seconds=time.monotonic() - start,
            thinking="\n\n".join(b.thinking for b in response.content
                                 if b.type == "thinking" and b.thinking),
        )


class FakeLLM:
    """Plays back a script instead of calling a model.

    script is a list of turns. Each turn is a list of (tool name, arguments)
    pairs, or a string for a turn where the model only talks:

        FakeLLM([
            [("list_tables", {})],
            [("record_relationship", {"from_column": "album.artist_id",
                                      "to_column": "artist.id"})],
            [("finish", {"summary": "a music shop"})],
        ])
    """

    model = "fake"

    def __init__(self, script):
        self.script = list(script)
        self.requests = []  # what the loop sent, so tests can look at it

    def complete(self, system, messages, tools):
        self.requests.append({"system": system, "messages": list(messages), "tools": tools})
        turn = self.script.pop(0) if self.script else "nothing left to do"
        if isinstance(turn, str):
            return Reply([{"type": "text", "text": turn}], [], turn, "end_turn", {"output": 1})
        number = len(self.requests)
        calls = [
            {"id": f"call_{number}_{i}", "name": name, "input": args}
            for i, (name, args) in enumerate(turn)
        ]
        content = [{"type": "tool_use", **call} for call in calls]
        return Reply(content, calls, "", "tool_use", {"input": 10, "output": 5})


class ReplayLLM:
    """Plays back the model's side of a recorded run, from its trace.jsonl.

    The tool calls, token counts and stop reasons are the recorded ones. So the
    loop does again what it did then, at the same price, and the tool results it
    gets can be compared with the recorded ones. skip leaves out the first
    replies, for a run that goes on from a saved state.
    """

    def __init__(self, trace_path, skip=0):
        events = [json.loads(line) for line in Path(trace_path).read_text("utf-8").splitlines()]
        self.model = events[0]["model"]
        self.replies = [e for e in events if e["type"] == "model"][skip:]
        self.requests = []

    def complete(self, system, messages, tools):
        self.requests.append({"system": system, "messages": list(messages), "tools": tools})
        e = self.replies.pop(0)
        content = [{"type": "text", "text": e["text"]}] if e["text"] else []
        content += [{"type": "tool_use", **call} for call in e["calls"]]
        return Reply(content, e["calls"], e["text"], e["stop_reason"], e["usage"])
