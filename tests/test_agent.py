import json
from contextlib import contextmanager

import pytest

from schema_archaeology import llm as llm_module
from schema_archaeology.agent import CantResume, Limits, Trace, plain, run_agent
from schema_archaeology.llm import ClaudeLLM, FakeLLM, cost
from schema_archaeology.tools import TOOLS

REL = ("record_relationship", {"from_column": "orders.customer_id", "to_column": "customer.id"})
BAD_REL = ("record_relationship", {"from_column": "orders.broken_id", "to_column": "customer.id"})
ISSUE = ("record_issue", {"table": "orders", "kind": "bad_value", "description": "negative total",
                          "evidence_query": "SELECT id FROM orders WHERE total < 0"})
FINISH = ("finish", {"summary": "a small shop"})


def test_loop_runs_tools_until_finish(shop):
    llm = FakeLLM([
        [("list_tables", {})],
        [("run_select", {"query": "SELECT nope FROM orders"})],  # a mistake to recover from
        [REL, BAD_REL, ISSUE],  # three calls in one step
        [FINISH],
        [("list_tables", {})],  # never reached
    ])
    run = run_agent(shop, llm)
    assert run.stopped == "finish"
    assert run.steps == 4
    assert [r["from"] for r in run.report["relationships"]] == ["orders.customer_id"]
    assert len(run.report["issues"]) == 1
    assert len(run.report["rejected"]) == 1
    assert run.report["summary"] == "a small shop"
    assert run.report["run"]["steps"] == 4


def test_conversation_only_grows_and_results_go_back_together(shop):
    llm = FakeLLM([[("list_tables", {})], [REL, BAD_REL, ISSUE], [FINISH]])
    run_agent(shop, llm)
    first, second, third = (request["messages"] for request in llm.requests)
    assert [m["role"] for m in first] == ["user"]
    assert [m["role"] for m in third] == ["user", "assistant", "user", "assistant", "user"]
    # each request starts with exactly what the one before it sent
    assert second[: len(first)] == first and third[: len(second)] == second

    results = third[-1]["content"]
    assert [r["type"] for r in results] == ["tool_result"] * 3 + ["text"]
    assert [r["tool_use_id"] for r in results[:3]] == [c["id"] for c in third[-2]["content"]]
    assert [r["is_error"] for r in results[:3]] == [False, True, False]
    assert results[1]["content"].startswith("rejected: 16 of 40")
    assert results[3]["text"] == "[58 steps left]"
    assert llm.requests[0]["tools"] == TOOLS


def test_tool_error_goes_back_to_the_model(shop):
    llm = FakeLLM([[("run_select", {"query": "SELECT nope FROM orders"})], [FINISH]])
    run = run_agent(shop, llm)
    result = llm.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and result["content"] == "error: no such column: nope"
    assert run.stopped == "finish"


def test_stops_at_the_step_limit_and_keeps_what_it_found(shop):
    llm = FakeLLM([[REL]] + [[("list_tables", {})]] * 50)
    run = run_agent(shop, llm, Limits(steps=5))
    assert run.stopped == "steps"
    assert run.steps == 5 and len(llm.requests) == 5
    assert len(run.report["relationships"]) == 1


def test_stops_when_the_model_stops_calling_tools(shop):
    run = run_agent(shop, FakeLLM([[REL], "I think that's everything."]))
    assert run.stopped == "end_turn"
    assert len(run.report["relationships"]) == 1


def test_other_budgets(shop):
    calls = [[("list_tables", {})]] * 50
    assert run_agent(shop, FakeLLM(calls), Limits(tokens=40)).stopped == "tokens"
    assert run_agent(shop, FakeLLM(calls), Limits(seconds=0)).stopped == "seconds"

    class Pricey(FakeLLM):
        model = "claude-opus-5-6"

        def complete(self, *args):
            reply = super().complete(*args)
            reply.usage = {"input": 100_000, "output": 10_000}
            return reply

    run = run_agent(shop, Pricey(calls), Limits(usd=1.0))
    # each step costs 0.40 + 0.20, so the second one crosses a dollar
    assert run.stopped == "usd" and run.steps == 2
    assert run.usd == pytest.approx(1.2)


def test_one_shot_makes_a_single_call(shop):
    llm = FakeLLM([[REL, ISSUE], [FINISH]])
    run = run_agent(shop, llm, one_shot=True)
    assert run.stopped == "one_shot" and len(llm.requests) == 1
    assert len(run.report["relationships"]) == 1 and len(run.report["issues"]) == 1


def test_hints_are_added_to_the_first_message(shop):
    llm = FakeLLM([[FINISH]])
    run_agent(shop, llm, hints="try orders.customer_id")
    assert llm.requests[0]["messages"][0]["content"].endswith("try orders.customer_id")


def test_trace_records_every_step(shop, tmp_path):
    path = tmp_path / "run" / "trace.jsonl"
    run_agent(shop, FakeLLM([[("list_tables", {})], [REL, BAD_REL], [FINISH]]), trace=Trace(path))
    events = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    assert [e["type"] for e in events] == [
        "start", "model", "tool", "model", "tool", "tool", "model", "tool", "end"]
    rejected = events[5]
    assert rejected["name"] == "record_relationship" and rejected["error"]
    assert rejected["result"].startswith("rejected:")
    assert events[-1]["stopped"] == "finish" and events[-1]["steps"] == 3


def test_cost():
    usage = {"input": 1_000_000, "output": 100_000, "cache_read": 2_000_000,
             "cache_write": 400_000}
    # 4.00 + 2.00 + 2 x 0.20 + 0.4 x 4.00 x 1.25
    assert cost("claude-opus-5-6", usage) == pytest.approx(8.4)
    assert cost("some-other-model", usage) == 0


def test_claude_request_and_reply(monkeypatch):
    """What gets sent to the API and how the answer is read, with no network."""
    sent = {}

    class Block:
        def __init__(self, **fields):
            self.__dict__.update(fields)

    class Messages:
        @contextmanager
        def stream(self, **kwargs):
            sent.update(kwargs)
            answer = Block(
                content=[
                    Block(type="thinking", thinking="Start with the tables."),
                    Block(type="text", text="Looking."),
                    Block(type="tool_use", id="toolu_1", name="list_tables", input={}),
                ],
                stop_reason="tool_use",
                usage=Block(input_tokens=12, output_tokens=34, cache_read_input_tokens=None,
                            cache_creation_input_tokens=56),
            )
            yield Block(get_final_message=lambda: answer)

    class Client:
        messages = Messages()

    anthropic = pytest.importorskip("anthropic")
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    llm = ClaudeLLM("claude-sonnet-5-6", effort="low")
    messages = [{"role": "user", "content": "go"}]
    reply = llm.complete("be careful", messages, TOOLS)

    assert sent["model"] == "claude-sonnet-5-6"
    assert sent["system"] == "be careful" and sent["messages"] is messages
    assert sent["tools"] == TOOLS
    assert sent["output_config"] == {"effort": "low"}
    assert sent["cache_control"] == {"type": "ephemeral"}
    assert sent["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert "temperature" not in sent  # these models reject it

    assert reply.tool_calls == [{"id": "toolu_1", "name": "list_tables", "input": {}}]
    assert reply.thinking == "Start with the tables."
    assert reply.text == "Looking." and reply.stop_reason == "tool_use"
    assert len(reply.content) == 3  # the thinking block goes back too
    assert reply.usage == {"input": 12, "output": 34, "cache_read": 0, "cache_write": 56}
    assert llm_module.DEFAULT_MODEL in llm_module.PRICES


def test_an_api_error_keeps_the_findings_and_the_bill(shop):
    class Drops(FakeLLM):
        def complete(self, *args):
            if len(self.requests) == 1:
                raise RuntimeError("connection lost")
            return super().complete(*args)

    trace = Trace()
    run = run_agent(shop, Drops([[REL]]), trace=trace)
    assert run.stopped == "error" and run.steps == 1
    assert len(run.report["relationships"]) == 1
    assert trace.events[-2]["error"] == "RuntimeError: connection lost"


def test_haiku_costs_more_past_100k_tokens():
    short = cost("claude-haiku-5-5", {"input": 100_000})
    assert cost("claude-haiku-5-5", {"input": 200_000}) == pytest.approx(10 * short)


def test_a_model_without_a_price_is_refused():
    # cost() would say $0.00 and the spending limits would never trigger
    with pytest.raises(ValueError, match="no price for claude-new"):
        ClaudeLLM("claude-new")


def test_broken_unicode_from_the_model_does_not_end_the_run(shop, tmp_path):
    path = tmp_path / "trace.jsonl"
    llm = FakeLLM([[("run_select", {"query": "SELECT '\ud800'"})], [FINISH]])
    assert run_agent(shop, llm, trace=Trace(path)).stopped == "finish"
    events = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    assert events[2]["error"]


def test_a_cut_off_reply_records_nothing(shop):
    """After max_tokens the last tool call can be half-written, so none are run."""
    class CutOff(FakeLLM):
        def complete(self, *args):
            reply = super().complete(*args)
            reply.stop_reason = "max_tokens"
            return reply

    run = run_agent(shop, CutOff([[REL]]))
    assert run.stopped == "max_tokens" and run.steps == 1
    assert run.report["relationships"] == []


def test_finish_in_the_same_step_as_claims_keeps_the_claims(shop):
    run = run_agent(shop, FakeLLM([[FINISH, REL, ISSUE]]))
    assert run.stopped == "finish"
    assert len(run.report["relationships"]) == 1 and len(run.report["issues"]) == 1


def test_the_prompts_do_not_name_what_was_planted():
    """The agent and the one-call baseline get the same words about issues, and
    neither is told which problems to expect."""
    from schema_archaeology.agent import SYSTEM, WHAT_COUNTS
    from schema_archaeology.baselines import ONE_CALL

    assert WHAT_COUNTS in SYSTEM and WHAT_COUNTS in ONE_CALL
    for hint in ("negative", "future", "total", "email", "malformed", "balance", "supervisor"):
        assert hint not in (SYSTEM + ONE_CALL).lower()


def test_the_state_is_whole_after_every_step_and_gone_after_finish(shop, tmp_path):
    state = tmp_path / "state.json"

    class Looks(FakeLLM):
        def complete(self, system, messages, tools):
            if self.requests:
                # what the file holds is what this request is about to send
                saved = json.loads(state.read_text("utf-8"))
                assert saved["messages"] == messages and saved["steps"] == len(self.requests)
                assert len(saved["report"]["relationships"]) == (len(self.requests) >= 2)
            return super().complete(system, messages, tools)

    run = run_agent(shop, Looks([[("list_tables", {})], [REL], [ISSUE], [FINISH]]), state=state)
    assert run.stopped == "finish" and not state.exists()


def test_a_stopped_run_goes_on_from_its_state(shop, tmp_path):
    state, path = tmp_path / "state.json", tmp_path / "trace.jsonl"
    first = run_agent(shop, FakeLLM([[("list_tables", {})], [REL], [ISSUE], [FINISH]]),
                      Limits(steps=2), Trace(path), state=state)
    assert first.stopped == "steps" and len(first.report["relationships"]) == 1

    # the second part, as another process would run it: nothing is shared but the two files
    rest = FakeLLM([[ISSUE], [FINISH]])
    run = run_agent(shop, rest, Limits(steps=10), Trace(path, append=True), state=state)
    assert run.stopped == "finish"
    # the steps and the bill are the whole run's, and so are the limits
    assert run.steps == 4 and run.usage == {"input": 40, "output": 20, "cache_read": 0,
                                            "cache_write": 0}
    assert len(run.report["relationships"]) == 1 and len(run.report["issues"]) == 1
    # the model was sent the conversation of the first part, and then its own results
    assert [m["role"] for m in rest.requests[0]["messages"]] == [
        "user", "assistant", "user", "assistant", "user"]
    assert rest.requests[1]["messages"][-1]["content"][-1]["text"] == "[7 steps left]"
    events = [json.loads(line)["type"] for line in path.read_text("utf-8").splitlines()]
    assert events == ["start", "model", "tool", "model", "tool", "end",
                      "resume", "model", "tool", "model", "tool", "end"]


def test_the_same_limit_stops_a_resumed_run_at_once(shop, tmp_path):
    state = tmp_path / "state.json"
    run_agent(shop, FakeLLM([[REL]] * 5), Limits(steps=2), state=state)
    again = FakeLLM([[FINISH]])
    run = run_agent(shop, again, Limits(steps=2), state=state)
    assert run.stopped == "steps" and run.steps == 2 and again.requests == []
    assert len(run.report["relationships"]) == 1


def test_a_run_does_not_go_on_with_another_prompt_or_model(shop, tmp_path):
    from schema_archaeology.agent import SYSTEM_NOTES

    state = tmp_path / "state.json"
    run_agent(shop, FakeLLM([[REL]] * 5), Limits(steps=1), state=state)
    with pytest.raises(CantResume, match="another model, prompt or set of tools"):
        run_agent(shop, FakeLLM([[FINISH]]), state=state, system=SYSTEM_NOTES)

    class Other(FakeLLM):
        model = "another"

    with pytest.raises(CantResume):
        run_agent(shop, Other([[FINISH]]), state=state)


def test_a_saved_reply_is_what_the_api_sent():
    """The model's replies are SDK objects. Saved and read back, they have to be the
    dicts the API sent, or a resumed run would send something else than a live one."""
    anthropic = pytest.importorskip("anthropic")
    content = [
        {"type": "thinking", "thinking": "Start with the tables.", "signature": "c2lnbmF0dXJl"},
        {"type": "redacted_thinking", "data": "b3BhcXVl"},
        {"type": "text", "text": "Looking."},
        {"type": "tool_use", "id": "toolu_1", "name": "run_select",
         "input": {"query": "SELECT 'é'", "limit": 5}},
    ]
    message = anthropic.types.Message.model_validate({
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
        "stop_reason": "tool_use", "stop_sequence": None, "content": content,
        "usage": {"input_tokens": 10, "output_tokens": 5}})
    assert json.loads(json.dumps(plain(message.content))) == content
    # the tool results are dicts already, and the first message is text
    assert plain(content) == content and plain("go") == "go"
