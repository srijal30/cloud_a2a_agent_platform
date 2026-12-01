"""Guard tests with fake permissions and a fake event writer. No network, no Firestore."""

import asyncio
import json

import pytest

from mcp_server import guard, permissions
from mcp_server.guard import current_identity, run_guarded

HEADERS = {"X-Agent-Id": "a1", "X-Run-Id": "r1", "X-Hop-Count": "2", "X-Owner-Uid": "u1"}


@pytest.fixture
def written(monkeypatch):
    events = []
    monkeypatch.setattr(guard.events, "add_event", events.append)
    monkeypatch.setattr(permissions, "load_grants", lambda agent_id: {"mcp:tool_x": True})
    return events


def test_failed_permission_read_denies(written, monkeypatch):
    def broken(agent_id):
        raise RuntimeError("firestore down")

    monkeypatch.setattr(permissions, "load_grants", broken)
    ran = []

    async def tool():
        ran.append(True)

    out = run(tool)
    assert out.is_error and not ran
    assert written[0].decision == "denied" and "permission check failed" in written[0].reason


def run(fn, kwargs=None, headers=HEADERS):
    return asyncio.run(run_guarded("tool_x", "mcp:tool_x", fn, kwargs or {}, headers))


def test_allowed_call_runs_tool_and_logs_event(written):
    async def tool(n: int):
        ident = current_identity()
        return {"double": n * 2, "agent": ident.agent_id, "owner": ident.owner_uid}

    out = run(tool, {"n": 21})
    assert not out.is_error
    assert json.loads(out.text) == {"double": 42, "agent": "a1", "owner": "u1"}
    [ev] = written
    assert (ev.decision, ev.agent_id, ev.run_id, ev.root_run_id, ev.target) == ("allowed", "a1", "r1", "r1", "mcp:tool_x")
    assert ev.latency_ms is not None


def test_denied_call_does_not_run_tool(written, monkeypatch):
    monkeypatch.setattr(permissions, "check_permission",
                        lambda agent_id, key: permissions.Decision(False, "not granted"))
    ran = []

    async def tool():
        ran.append(True)

    out = run(tool)
    assert out.is_error and not ran
    assert json.loads(out.text) == {"error": "permission_denied", "key": "mcp:tool_x", "message": "not granted"}
    assert written[0].decision == "denied"


def test_tool_exception_becomes_error_result(written):
    async def tool():
        raise ValueError("bad input")

    out = run(tool)
    assert out.is_error
    assert json.loads(out.text)["message"] == "ValueError: bad input"
    assert "bad input" in written[0].reason


def test_event_write_failure_does_not_break_tool(monkeypatch):
    def boom(event):
        raise RuntimeError("firestore down")

    monkeypatch.setattr(guard.events, "add_event", boom)
    monkeypatch.setattr(permissions, "load_grants", lambda agent_id: {"mcp:tool_x": True})

    async def tool():
        return "fine"

    assert run(tool).text == "fine"


def test_identity_headers_are_case_insensitive_and_root_defaults_to_run():
    ident = guard.identity_from_headers({"x-agent-id": "a", "x-run-id": "r", "x-hop-count": "junk"})
    assert (ident.agent_id, ident.root_run_id, ident.hop_count) == ("a", "r", 0)
