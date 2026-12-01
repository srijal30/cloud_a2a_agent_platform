"""check_permission: the one place every tool call and A2A send is decided.

Deny by default: a call is allowed only if the agent's grants map has the key set to true.
Grants are read fresh from Firestore on every call (no cache), so a revoke applies to the very next call.
"""

from dataclasses import dataclass

from db import permissions


@dataclass
class Decision:
    allow: bool
    reason: str


def load_grants(agent_id: str) -> dict[str, bool]:
    """The agent's grants, or {} if it has none (or no identity)."""
    if not agent_id:
        return {}
    doc = permissions.get_permissions(agent_id)
    return doc.grants if doc else {}


def decide(grants: dict[str, bool], key: str) -> Decision:
    if grants.get(key) is True:
        return Decision(allow=True, reason="granted")
    if key in grants:
        return Decision(allow=False, reason=f"{key} is turned off for this agent")
    return Decision(allow=False, reason=f"{key} is not granted to this agent")


def check_permission(agent_id: str, key: str) -> Decision:
    """Blocking (one Firestore read); call it from a thread in async code."""
    return decide(load_grants(agent_id), key)
