"""Agent loop tests with a scripted fake LLM. No network."""

import asyncio

import pytest

from backend.runtime.llm.base import LLMReply, ToolCall, ToolSpec
from backend.runtime.llm.gemini import _to_contents, clean_schema
from backend.runtime.loop import (MAX_STEPS, MAX_TOOL_RESULT_CHARS, Agent, CallResult, RunContext,
                                  StepLimitReached, run_agent)

class ScriptedLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    async def chat(self, system, messages, tools):
        self.seen.append(list(messages))
        return self.replies.pop(0)


class EchoTools:
    def __init__(self, fail=False, big=False):
        self.fail, self.big = fail, big

    async def list_tools(self):
        return [ToolSpec("echo", "Echo text.", {"type": "object"})]

    async def call(self, name, args):
        if self.fail:
            raise ValueError("boom")
        return CallResult("x" * 10_000 if self.big else args.get("text", ""))


def run(llm, tools):
    saved = []
    ctx = RunContext(run_id="r1", save_message=saved.append)
    out = asyncio.run(run_agent(Agent("a", "be brief"), "hi", llm, tools, ctx))
    return out, saved


def call(text="hello"):
    return LLMReply(text=None, tool_calls=[ToolCall("c1", "echo", {"text": text})], raw=None)


def test_finishes_without_tools():
    out, saved = run(ScriptedLLM([LLMReply("done", [], None)]), EchoTools())
    assert out == "done"
    assert [m.role for m in saved] == ["user", "model"]


def test_tool_call_then_answer():
    llm = ScriptedLLM([call("hello"), LLMReply("it said hello", [], None)])
    out, saved = run(llm, EchoTools())
    assert out == "it said hello"
    assert [m.role for m in saved] == ["user", "model", "tool", "model"]
    assert saved[2].tool_result.content == "hello"
    assert not saved[2].tool_result.is_error


def test_tool_exception_becomes_error_result():
    out, saved = run(ScriptedLLM([call(), LLMReply("tool failed", [], None)]), EchoTools(fail=True))
    assert out == "tool failed"
    assert saved[2].tool_result.is_error
    assert "boom" in saved[2].tool_result.content


def test_tool_result_truncated():
    _, saved = run(ScriptedLLM([call(), LLMReply("ok", [], None)]), EchoTools(big=True))
    assert len(saved[2].tool_result.content) < MAX_TOOL_RESULT_CHARS + 50


def test_step_limit():
    with pytest.raises(StepLimitReached):
        run(ScriptedLLM([call()] * MAX_STEPS), EchoTools())


def test_clean_schema_strips_unsupported_keys():
    schema = {"$schema": "x", "type": "object", "additionalProperties": False,
              "properties": {"q": {"type": ["string", "null"], "default": "a"}}}
    assert clean_schema(schema) == {"type": "object",
                                    "properties": {"q": {"type": "string", "nullable": True}}}


def test_raw_model_turn_replayed_and_tool_results_grouped():
    llm = ScriptedLLM([
        LLMReply(None, [ToolCall("c1", "echo", {"text": "a"}), ToolCall("c2", "echo", {"text": "b"})],
                 raw={"role": "model", "parts": [
                     {"function_call": {"id": "c1", "name": "echo", "args": {"text": "a"}},
                      "thought_signature": "AP9hYmM="},
                     {"function_call": {"id": "c2", "name": "echo", "args": {"text": "b"}}}]}),
        LLMReply("ab", [], None),
    ])
    run(llm, EchoTools())
    contents = _to_contents(llm.seen[1])
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert contents[1].parts[0].thought_signature == b"\x00\xffabc"
    assert [p.function_response.id for p in contents[2].parts] == ["c1", "c2"]
