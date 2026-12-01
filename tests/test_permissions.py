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
    assert permissions.check_permission("a1", "mcp:web_search") == permissions.Decision(True, "granted")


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
