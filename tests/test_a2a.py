"""A2A endpoint and Agent Card tests with fake agents and a fake start_run. No network, no Firestore."""

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.agents import service as agents_service
from backend.main import app
from backend.runtime import service
from db.models import AgentDoc, Skill
from mcp_server.tools.a2a import permission_key

TOKEN = "test-token"
WRITER = AgentDoc(owner_uid="u1", name="Writer", description="Writes.", instructions="Write.",
                  skills=[Skill(id="write_summary", name="Write summary", description="Summarize.")])


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(config, "INTERNAL_TOKEN", TOKEN)
    monkeypatch.setattr(config, "AGENTS_URL", "http://agents.test")

    async def get_agent(agent_id):
        return WRITER if agent_id == "w1" else None

    monkeypatch.setattr(agents_service, "get_agent", get_agent)
    return TestClient(app)


@pytest.fixture
def runs(monkeypatch):
    calls = []

    async def fake_start_run(req, on_message=None):
        calls.append(req)
        if req.input == "fail please":
            return service.RunOutcome("run-2", req.root_run_id, "failed", None, "StepLimitReached: too long")
        return service.RunOutcome("run-2", req.root_run_id, "done", "a summary", None)

    monkeypatch.setattr(service, "start_run", fake_start_run)
    return calls


def send(client, text="Summarize this", method="SendMessage", token=TOKEN, agent="w1", **meta):
    metadata = {"skill_id": "write_summary", "owner_uid": "u1", "hop_count": 1,
                "parent_run_id": "run-1", "root_run_id": "run-1", **meta}
    body = {"jsonrpc": "2.0", "id": "req-1", "method": method,
            "params": {"message": {"role": "ROLE_USER", "messageId": "m1", "parts": [{"text": text}],
                                   "metadata": metadata}}}
    return client.post(f"/agents/{agent}/a2a", json=body, headers={"X-Internal-Token": token})


def test_completed_task(client, runs):
    resp = send(client)
    assert resp.status_code == 200
    task = resp.json()["result"]["task"]
    assert task["id"] == "run-2" and task["contextId"] == "run-1"
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"
    assert task["status"]["timestamp"].endswith("Z")
    assert task["artifacts"][0]["parts"] == [{"text": "a summary"}]
    [req] = runs
    assert (req.agent_id, req.trigger, req.owner_uid, req.parent_run_id, req.root_run_id, req.hop_count) == \
        ("w1", "a2a", "u1", "run-1", "run-1", 1)


def test_failed_run_is_failed_task(client, runs):
    task = send(client, text="fail please").json()["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_FAILED"
    assert "StepLimitReached" in task["status"]["message"]["parts"][0]["text"]
    assert "artifacts" not in task


def test_hop_limit_rejects_without_running(client, runs):
    task = send(client, hop_count=4).json()["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_REJECTED"
    assert "hop limit" in task["status"]["message"]["parts"][0]["text"]
    assert runs == []


def test_unknown_skill_rejected(client, runs):
    task = send(client, skill_id="draw").json()["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_REJECTED"
    assert runs == []


@pytest.mark.parametrize("kwargs", [{"agent": "nope"}, {"owner_uid": "someone-else"}])
def test_unknown_or_other_owners_agent(client, runs, kwargs):
    err = send(client, **kwargs).json()["error"]
    assert err["code"] == -32602 and "unknown agent" in err["message"]
    assert runs == []


def test_wrong_method(client, runs):
    assert send(client, method="message/send").json()["error"]["code"] == -32601


def test_missing_metadata_is_invalid_params(client, runs):
    body = {"jsonrpc": "2.0", "id": 1, "method": "SendMessage",
            "params": {"message": {"role": "ROLE_USER", "messageId": "m", "parts": [{"text": "x"}]}}}
    resp = client.post("/agents/w1/a2a", json=body, headers={"X-Internal-Token": TOKEN})
    assert resp.json()["error"]["code"] == -32602


def test_bad_token_is_401(client, runs):
    assert send(client, token="wrong").status_code == 401
    assert runs == []


def test_agent_card(client):
    card = client.get("/agents/w1/.well-known/agent-card.json").json()
    assert card["supportedInterfaces"] == [{"url": "http://agents.test/agents/w1/a2a",
                                            "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}]
    assert card["skills"][0]["id"] == "write_summary"
    assert card["defaultInputModes"] == ["text/plain"]
    assert client.get("/agents/nope/.well-known/agent-card.json").status_code == 404


def test_send_to_agent_permission_key():
    assert permission_key({"agent_id": "w1", "skill_id": "write_summary"}) == "a2a:w1:write_summary"
