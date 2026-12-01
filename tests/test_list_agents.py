"""list_agents tool tests with fake storage and grants. No Firestore."""

import asyncio

import pytest

from db.models import AgentDoc
from mcp_server import guard, permissions
from mcp_server.tools import a2a


def agent(name):
    return AgentDoc(owner_uid="u1", name=name, description=f"{name} agent", instructions="...")


AGENTS = [("researcher", agent("Researcher")), ("writer", agent("Writer")), ("editor", agent("Editor"))]


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    owners = []

    def by_owner(owner_uid):
        owners.append(owner_uid)
        return AGENTS

    monkeypatch.setattr(a2a.agents, "list_agents_by_owner", by_owner)
    guard._identity.set(guard.Identity(agent_id="researcher", run_id="r", root_run_id="r",
                                       hop_count=0, owner_uid="u1"))
    return owners


def grant(monkeypatch, grants):
    monkeypatch.setattr(permissions, "load_grants", lambda agent_id: grants if agent_id == "researcher" else {})


def test_lists_only_agents_the_caller_may_call(setup, monkeypatch):
    grant(monkeypatch, {"a2a:writer": True, "a2a:editor": False, "a2a:researcher": True})
    out = asyncio.run(a2a.list_agents())
    assert setup == ["u1"]
    assert out == [{"agent_id": "writer", "name": "Writer", "description": "Writer agent"}]  # never itself


def test_empty_without_a2a_grants(monkeypatch):
    grant(monkeypatch, {"mcp:list_agents": True, "mcp:call_agent": True})
    assert asyncio.run(a2a.list_agents()) == []
