"""/api runs, messages and events against the Firestore emulator, with a scripted model and fake tools."""

import time
from datetime import timedelta

import pytest

from backend.runtime import service
from backend.runtime.llm.base import LLMReply, ToolCall, ToolSpec
from backend.runtime.loop import CallResult
from db import runs
from db.models import RunDoc, utcnow

AGENT = {"name": "Helper", "description": "Helps.", "instructions": "Help."}


class ScriptedLLM:
    def __init__(self, *args, **kwargs):
        self.replies = [LLMReply(None, [ToolCall("c1", "echo", {"text": "hi"})], {"role": "model", "parts": []}),
                        LLMReply("all done", [], None)]

    async def chat(self, system, messages, tools):
        if any(m.text == "please fail" for m in messages):
            raise RuntimeError("model exploded")
        return self.replies.pop(0)


class FakeTools:
    def __init__(self, url, token, ident, google_auth=False):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def list_tools(self):
        return [ToolSpec("echo", "Echo.", {"type": "object"})]

    async def call(self, name, args):
        return CallResult(args["text"])


@pytest.fixture(autouse=True)
def fake_runtime(monkeypatch):
    monkeypatch.setattr(service, "GeminiLLM", ScriptedLLM)
    monkeypatch.setattr(service, "McpTools", FakeTools)


def wait_until_finished(api, h, run_id, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = api.get(f"/api/runs/{run_id}", headers=h).json()
        if run["status"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def start(api, h, text="say hi"):
    agent_id = api.post("/api/agents", json=AGENT, headers=h).json()["id"]
    resp = api.post(f"/api/agents/{agent_id}/runs", json={"input": text}, headers=h)
    assert resp.status_code == 202, resp.text
    return agent_id, resp.json()


def test_run_lifecycle(api, register):
    h = register()
    agent_id, started = start(api, h)
    assert started["root_run_id"] == started["run_id"]
    run = wait_until_finished(api, h, started["run_id"])
    assert (run["status"], run["output"], run["step_count"], run["trigger"]) == ("done", "all done", 2, "manual")
    assert run["agent_id"] == agent_id and run["finished_at"]

    msgs = api.get(f"/api/runs/{run['id']}/messages", headers=h).json()
    assert [m["role"] for m in msgs] == ["user", "model", "tool", "model"]
    assert msgs[1]["tool_calls"] == [{"id": "c1", "name": "echo", "args": {"text": "hi"}}]
    assert msgs[2]["tool_result"]["content"] == "hi"
    assert "raw" not in msgs[1]  # provider internals stay server-side

    assert [r["id"] for r in api.get(f"/api/runs?root_run_id={run['id']}", headers=h).json()] == [run["id"]]


def test_events_polling(api, register):
    h = register()
    _, started = start(api, h)
    root = started["root_run_id"]
    wait_until_finished(api, h, root)

    out = api.get(f"/api/events?root_run_id={root}", headers=h).json()
    assert out["root_status"] == "done"
    assert [e["action"] for e in out["events"]] == ["run_started", "run_done"]

    after = out["events"][0]["ts"]
    later = api.get("/api/events", params={"root_run_id": root, "after": after}, headers=h).json()
    assert [e["action"] for e in later["events"]] == ["run_done"]
    last = api.get("/api/events", params={"root_run_id": root, "after": out["events"][-1]["ts"]}, headers=h).json()
    assert last["events"] == []


def test_failed_run(api, register):
    h = register()
    _, started = start(api, h, text="please fail")
    run = wait_until_finished(api, h, started["run_id"])
    assert run["status"] == "failed" and "model exploded" in run["error"]
    events = api.get(f"/api/events?root_run_id={run['id']}", headers=h).json()
    assert events["root_status"] == "failed" and events["events"][-1]["action"] == "run_failed"


def test_other_users_runs_are_invisible(api, register):
    alice, bob = register("alice"), register("bob")
    agent_id, started = start(api, alice)
    run_id = started["run_id"]
    wait_until_finished(api, alice, run_id)

    assert api.post(f"/api/agents/{agent_id}/runs", json={"input": "x"}, headers=bob).status_code == 404
    assert api.get(f"/api/runs/{run_id}", headers=bob).status_code == 404
    assert api.get(f"/api/runs/{run_id}/messages", headers=bob).status_code == 404
    assert api.get(f"/api/events?root_run_id={run_id}", headers=bob).status_code == 404
    assert api.get(f"/api/runs?root_run_id={run_id}", headers=bob).json() == []


def test_unknown_agent_and_bad_input(api, register):
    h = register()
    assert api.post("/api/agents/nope/runs", json={"input": "x"}, headers=h).status_code == 404
    agent_id = api.post("/api/agents", json=AGENT, headers=h).json()["id"]
    assert api.post(f"/api/agents/{agent_id}/runs", json={"input": ""}, headers=h).status_code == 422


def test_stale_running_run_is_reported_failed(api, register):
    h = register()
    me = api.get("/api/me", headers=h).json()
    run_id = runs.new_run_id()
    runs.create_run(run_id, RunDoc(owner_uid=me["uid"], agent_id="a", trigger="manual", root_run_id=run_id,
                                   input="x", started_at=utcnow() - timedelta(hours=1)))
    run = api.get(f"/api/runs/{run_id}", headers=h).json()
    assert run["status"] == "failed" and "interrupted" in run["error"]
    assert runs.get_run(run_id).status == "failed"  # and it's saved, not just reported
