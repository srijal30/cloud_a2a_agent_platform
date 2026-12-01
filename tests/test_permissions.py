"""check_permission: deny by default, read fresh every call. Fake storage, no Firestore."""

import pytest

from db.models import PermissionsDoc
from mcp_server import permissions

STORE: dict[str, PermissionsDoc] = {}


@pytest.fixture(autouse=True)
def fake_store(monkeypatch):
    STORE.clear()
    monkeypatch.setattr(permissions.permissions, "get_permissions", STORE.get)


def test_granted_key_is_allowed():
    STORE["a1"] = PermissionsDoc(owner_uid="u1", grants={"mcp:web_search": True})
    assert permissions.check_permission("a1", "mcp:web_search") == permissions.Decision(True, "granted", "mcp:web_search")


@pytest.mark.parametrize("grants,reason", [
    ({}, "not granted"),
    ({"mcp:web_fetch": True}, "not granted"),
    ({"mcp:web_search": False}, "turned off"),
])
def test_missing_or_false_is_denied(grants, reason):
    STORE["a1"] = PermissionsDoc(owner_uid="u1", grants=grants)
    decision = permissions.check_permission("a1", "mcp:web_search")
    assert not decision.allow and reason in decision.reason and "mcp:web_search" in decision.reason


def test_agent_without_permissions_doc_or_identity_is_denied():
    assert not permissions.check_permission("ghost", "mcp:web_search").allow
    assert not permissions.check_permission("", "mcp:web_search").allow


def test_revoke_applies_to_the_next_call():
    STORE["a1"] = PermissionsDoc(owner_uid="u1", grants={"mcp:notes_write": True})
    assert permissions.check_permission("a1", "mcp:notes_write").allow
    STORE["a1"] = PermissionsDoc(owner_uid="u1", grants={"mcp:notes_write": False})
    assert not permissions.check_permission("a1", "mcp:notes_write").allow


def test_note_write_grant_also_allows_read():
    STORE["a1"] = PermissionsDoc(owner_uid="u1", grants={"note:log:write": True, "note:faq:read": True})
    assert permissions.check_permission("a1", "note:log:read").allow
    assert permissions.check_permission("a1", "note:faq:read").allow
    assert not permissions.check_permission("a1", "note:faq:write").allow  # read doesn't imply write


def test_every_key_must_be_granted_and_the_failing_one_is_named():
    STORE["a1"] = PermissionsDoc(owner_uid="u1", grants={"mcp:notes_write": True, "note:log:read": True})
    decision = permissions.check_permission("a1", ["mcp:notes_write", "note:log:write"])
    assert not decision.allow and decision.key == "note:log:write"
    decision = permissions.check_permission("a1", ["mcp:notes_read", "note:log:read"])
    assert not decision.allow and decision.key == "mcp:notes_read"  # the tool itself isn't granted
    STORE["a1"].grants["mcp:notes_read"] = True
    decision = permissions.check_permission("a1", ["mcp:notes_read", "note:log:read"])
    assert decision.allow and decision.key == "note:log:read"  # most specific key is reported
