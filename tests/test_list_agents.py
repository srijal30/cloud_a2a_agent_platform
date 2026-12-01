"""list_agents tool tests with fake storage and permissions. No Firestore."""

import asyncio

import pytest

from db.models import AgentDoc, Skill
from mcp_server import guard, permissions
from mcp_server.tools import a2a


def agent(name, *skill_ids):
    return AgentDoc(owner_uid="u1", name=name, description=f"{name} agent", instructions="...",
                    skills=[Skill(id=s, name=s, description=f"does {s}") for s in skill_ids])


AGENTS = [("researcher", agent("Researcher", "research")),
          ("writer", agent("Writer", "write_summary", "publish")),
          ("mute", agent("Mute"))]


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


def test_lists_other_agents_of_same_owner(setup):
    out = asyncio.run(a2a.list_agents())
    assert setup == ["u1"]
    assert [a["agent_id"] for a in out] == ["writer"]  # not itself, not agents without skills
    assert [s["id"] for s in out[0]["skills"]] == ["write_summary", "publish"]


def test_hides_skills_the_caller_may_not_use(monkeypatch):
    monkeypatch.setattr(permissions, "check_permission",
                        lambda agent_id, key: permissions.Decision(key == "a2a:writer:write_summary", "test"))
    out = asyncio.run(a2a.list_agents())
    assert [s["id"] for s in out[0]["skills"]] == ["write_summary"]


def test_hides_agents_with_no_allowed_skills(monkeypatch):
    monkeypatch.setattr(permissions, "check_permission", lambda agent_id, key: permissions.Decision(False, "no"))
    assert asyncio.run(a2a.list_agents()) == []
