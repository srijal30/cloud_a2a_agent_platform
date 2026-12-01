"""/api auth, agents, permissions and tools routes, against the Firestore emulator."""

import uuid

import pytest

from backend import config
from backend.runtime import service as runtime_service
from backend.runtime.llm.base import ToolSpec

AGENT = {"name": "Writer", "description": "Writes.", "instructions": "Write well."}


def reg_body(username=None, key="test-registration-key"):
    return {"username": username or f"u-{uuid.uuid4().hex[:6]}", "password": "password123", "registration_key": key}


# --- Auth ---


def test_register_login_me(api):
    body = reg_body()
    resp = api.post("/api/auth/register", json=body)
    assert resp.status_code == 201
    assert "role" not in resp.json()["user"] and resp.json()["expires_in"] == 12 * 3600

    login = api.post("/api/auth/login", json={"username": body["username"].upper(), "password": "password123"})
    assert login.status_code == 200
    me = api.get("/api/me", headers={"Authorization": f"Bearer {login.json()['token']}"})
    assert me.json()["username"] == body["username"].lower()


def test_register_needs_the_key(api, monkeypatch):
    wrong = api.post("/api/auth/register", json=reg_body(key="nope"))
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "bad_registration_key"
    monkeypatch.setattr(config, "REGISTRATION_KEY", "")
    closed = api.post("/api/auth/register", json=reg_body(key=""))
    assert closed.status_code == 403 and closed.json()["error"]["code"] == "registration_closed"


def test_existing_users_can_log_in_after_key_changes(api, monkeypatch):
    body = reg_body()
    api.post("/api/auth/register", json=body)
    monkeypatch.setattr(config, "REGISTRATION_KEY", "rotated")
    assert api.post("/api/auth/login", json={"username": body["username"], "password": "password123"}).status_code == 200


def test_duplicate_username_case_insensitive(api):
    body = reg_body()
    api.post("/api/auth/register", json=body)
    dup = api.post("/api/auth/register", json={**body, "username": body["username"].upper()})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "username_taken"


@pytest.mark.parametrize("username,password", [("nobody-here", "password123"), (None, "wrong-password")])
def test_bad_login_is_401_with_same_message(api, username, password):
    body = reg_body()
    api.post("/api/auth/register", json=body)
    resp = api.post("/api/auth/login", json={"username": username or body["username"], "password": password})
    assert resp.status_code == 401
    assert resp.json() == {"error": {"code": "bad_credentials", "message": "invalid username or password"}}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer junk"}, {"Authorization": "Basic abc"}])
def test_protected_routes_need_a_valid_token(api, headers):
    resp = api.get("/api/me", headers=headers)
    assert resp.status_code == 401 and resp.json()["error"]["code"] == "unauthorized"


def test_validation_errors_use_the_error_shape(api):
    resp = api.post("/api/auth/register", json={"username": "a", "password": "short", "registration_key": "k"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
    assert "username" in resp.json()["error"]["message"]


# --- Agents ---


def test_agent_crud(api, register):
    h = register()
    created = api.post("/api/agents", json=AGENT, headers=h)
    assert created.status_code == 201
    agent_id = created.json()["id"]

    assert [a["id"] for a in api.get("/api/agents", headers=h).json()] == [agent_id]
    got = api.get(f"/api/agents/{agent_id}", headers=h).json()
    assert got["name"] == "Writer" and "skills" not in got

    patched = api.patch(f"/api/agents/{agent_id}", json={"description": "Writes better."}, headers=h).json()
    assert patched["description"] == "Writes better." and patched["instructions"] == "Write well."

    assert api.get(f"/api/agents/{agent_id}/permissions", headers=h).json()["grants"] == {}  # grants nothing

    assert api.delete(f"/api/agents/{agent_id}", headers=h).status_code == 204
    assert api.get(f"/api/agents/{agent_id}", headers=h).status_code == 404
    assert api.get("/api/agents", headers=h).json() == []


def test_other_users_agents_are_invisible(api, register):
    alice, bob = register("alice"), register("bob")
    agent_id = api.post("/api/agents", json=AGENT, headers=alice).json()["id"]

    assert api.get("/api/agents", headers=bob).json() == []
    for method, path, body in [("get", f"/api/agents/{agent_id}", None),
                               ("patch", f"/api/agents/{agent_id}", {"name": "mine now"}),
                               ("delete", f"/api/agents/{agent_id}", None),
                               ("get", f"/api/agents/{agent_id}/permissions", None),
                               ("patch", f"/api/agents/{agent_id}/permissions", {"key": "mcp:web_search", "value": True})]:
        resp = api.request(method.upper(), path, json=body, headers=bob)
        assert resp.status_code == 404, (method, path)
    assert api.get(f"/api/agents/{agent_id}", headers=alice).json()["name"] == "Writer"  # untouched


def test_agent_validation(api, register):
    h = register()
    resp = api.post("/api/agents", json={**AGENT, "description": ""}, headers=h)
    assert resp.status_code == 422 and "description" in resp.json()["error"]["message"]


# --- Permissions ---


def test_set_and_replace_grants(api, register):
    h = register()
    agent_id = api.post("/api/agents", json=AGENT, headers=h).json()["id"]
    url = f"/api/agents/{agent_id}/permissions"

    api.patch(url, json={"key": "mcp:web_search", "value": True}, headers=h)
    api.patch(url, json={"key": "note:research-log:write", "value": True}, headers=h)
    out = api.patch(url, json={"key": "a2a:demo-writer", "value": False}, headers=h).json()
    assert out["grants"] == {"mcp:web_search": True, "note:research-log:write": True, "a2a:demo-writer": False}
    assert out["updated_by"]

    out = api.put(url, json={"grants": {"mcp:notes_read": True}}, headers=h).json()
    assert out["grants"] == {"mcp:notes_read": True}
    assert api.get(url, headers=h).json()["grants"] == {"mcp:notes_read": True}


@pytest.mark.parametrize("key", ["web_search", "mcp:Web.Search", "a2a:agent:skill", "note:Log:read",
                                 "note:log:delete", "note:log", "admin:all"])
def test_invalid_permission_keys_rejected(api, register, key):
    h = register()
    agent_id = api.post("/api/agents", json=AGENT, headers=h).json()["id"]
    url = f"/api/agents/{agent_id}/permissions"
    assert api.patch(url, json={"key": key, "value": True}, headers=h).status_code == 422
    assert api.put(url, json={"grants": {key: True}}, headers=h).status_code == 422


# --- Tools ---


def test_tools_list_has_permission_keys(api, register, monkeypatch):
    async def fake_list_tools(owner_uid):
        return [ToolSpec("web_search", "Search.", {"type": "object"}),
                ToolSpec("call_agent", "Call an agent.", {"type": "object"})]

    monkeypatch.setattr(runtime_service, "list_tools", fake_list_tools)
    tools = api.get("/api/tools", headers=register()).json()
    assert [(t["name"], t["permission_key"]) for t in tools] == [("web_search", "mcp:web_search"),
                                                                 ("call_agent", "mcp:call_agent")]
