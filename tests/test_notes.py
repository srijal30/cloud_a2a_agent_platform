"""Notes: the user's /api/notes routes (against the emulator) and the agents' notes tools (fake grants)."""

import asyncio
import json

import pytest

from db import notes
from db.models import NoteDoc
from mcp_server import guard, permissions
from mcp_server.guard import run_guarded
from mcp_server.tools import notes as notes_tools

# --- /api/notes (the user) ---


def test_note_crud(api, register):
    h = register()
    created = api.post("/api/notes", json={"name": "style-guide", "text": "Be brief."}, headers=h)
    assert created.status_code == 201 and created.json()["updated_by"] == "user"
    assert api.post("/api/notes", json={"name": "style-guide"}, headers=h).status_code == 409

    updated = api.patch("/api/notes/style-guide", json={"text": "Be very brief."}, headers=h).json()
    assert updated["text"] == "Be very brief."
    assert [n["name"] for n in api.get("/api/notes", headers=h).json()] == ["style-guide"]

    assert api.delete("/api/notes/style-guide", headers=h).status_code == 204
    assert api.get("/api/notes", headers=h).json() == []
    assert api.patch("/api/notes/style-guide", json={"text": "x"}, headers=h).status_code == 404


@pytest.mark.parametrize("name", ["Style", "a_b", "a__b", "-lead", "has space", "x" * 65])
def test_bad_note_names_rejected(api, register, name):
    assert api.post("/api/notes", json={"name": name}, headers=register()).status_code == 422


def test_notes_are_per_user(api, register):
    alice, bob = register("alice"), register("bob")
    api.post("/api/notes", json={"name": "plan", "text": "alice's"}, headers=alice)
    assert api.get("/api/notes", headers=bob).json() == []
    assert api.patch("/api/notes/plan", json={"text": "bob was here"}, headers=bob).status_code == 404
    assert api.delete("/api/notes/plan", headers=bob).status_code == 404
    assert api.post("/api/notes", json={"name": "plan", "text": "bob's own"}, headers=bob).status_code == 201
    assert api.get("/api/notes", headers=alice).json()[0]["text"] == "alice's"


# --- notes tools (an agent) ---

STORE: dict[tuple[str, str], NoteDoc] = {}
GRANTS: dict[str, bool] = {}
HEADERS = {"X-Agent-Id": "a1", "X-Owner-Uid": "u1", "X-Run-Id": "r1"}


@pytest.fixture
def agent_env(monkeypatch):
    STORE.clear()
    GRANTS.clear()
    for name, text in [("log", "first"), ("faq", "answers"), ("secret", "hidden")]:
        STORE[("u1", name)] = NoteDoc(owner_uid="u1", name=name, text=text)

    def set_text(owner, name, text, by):
        if (owner, name) not in STORE:
            return False
        STORE[(owner, name)] = STORE[(owner, name)].model_copy(update={"text": text, "updated_by": by})
        return True

    def append_text(owner, name, text, by):
        note = STORE.get((owner, name))
        return note is not None and set_text(owner, name, f"{note.text}\n{text}", by)

    monkeypatch.setattr(notes_tools.notes, "get_note", lambda owner, name: STORE.get((owner, name)))
    monkeypatch.setattr(notes_tools.notes, "list_notes_by_owner",
                        lambda owner: [n for (o, _), n in STORE.items() if o == owner])
    monkeypatch.setattr(notes_tools.notes, "set_text", set_text)
    monkeypatch.setattr(notes_tools.notes, "append_text", append_text)
    monkeypatch.setattr(permissions, "load_grants", lambda agent_id: GRANTS)
    events = []
    monkeypatch.setattr(guard.events, "add_event", events.append)
    return events


def call(tool: str, **kwargs):
    fn = getattr(notes_tools, tool)
    keys = notes_tools.permission_keys(tool)(kwargs) if tool != "notes_list" else ["mcp:notes_list"]
    return asyncio.run(run_guarded(tool, keys, fn, kwargs, HEADERS))


def test_notes_list_shows_only_granted_notes_with_access(agent_env):
    GRANTS.update({"mcp:notes_list": True, "note:log:write": True, "note:faq:read": True})
    out = json.loads(call("notes_list").text)
    assert sorted((n["name"], n["access"]) for n in out) == [("faq", "read"), ("log", "write")]


def test_read_and_append_with_grants(agent_env):
    GRANTS.update({"mcp:notes_read": True, "mcp:notes_append": True, "note:log:write": True})
    assert json.loads(call("notes_read", name="log").text)["text"] == "first"  # write includes read
    assert not call("notes_append", name="log", text="second").is_error
    assert STORE[("u1", "log")].text == "first\nsecond"
    assert STORE[("u1", "log")].updated_by == "agent:a1"


def test_write_denied_on_read_only_note(agent_env):
    GRANTS.update({"mcp:notes_write": True, "note:faq:read": True})
    out = call("notes_write", name="faq", text="overwritten")
    assert out.is_error and json.loads(out.text)["key"] == "note:faq:write"
    assert STORE[("u1", "faq")].text == "answers"
    assert agent_env[-1].decision == "denied" and agent_env[-1].target == "note:faq:write"


def test_ungranted_note_and_missing_tool_grant_are_denied(agent_env):
    GRANTS.update({"mcp:notes_read": True, "note:log:read": True})
    assert call("notes_read", name="secret").is_error              # no note grant
    GRANTS.update({"note:secret:read": True})
    GRANTS["mcp:notes_read"] = False
    assert call("notes_read", name="secret").is_error              # tool turned off
    assert agent_env[-1].reason == "mcp:notes_read is turned off for this agent"


def test_granted_but_deleted_note_is_a_clear_error(agent_env):
    GRANTS.update({"mcp:notes_read": True, "note:gone:read": True})
    out = call("notes_read", name="gone")
    assert out.is_error and "no note named 'gone'" in out.text


def test_note_ids_cannot_collide():
    with pytest.raises(ValueError):
        notes._ref("u1", "a__b")  # underscores aren't allowed in names, so {owner}__{name} is unambiguous
