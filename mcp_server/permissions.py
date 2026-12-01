"""check_permission: the one place every tool call and A2A call is decided.

Deny by default: a key is allowed only if the agent's grants map has it set to true.
Grants are read fresh from Firestore on every call (no cache), so a revoke applies to the very next call.

Key formats: mcp:<tool>, a2a:<agent_id>, note:<name>:read, note:<name>:write (write also allows read).
"""

from dataclasses import dataclass

from db import permissions


@dataclass
class Decision:
    allow: bool
    reason: str
    key: str = ""  # the key that decided it (for a denial, the first key that failed)


def load_grants(agent_id: str) -> dict[str, bool]:
    """The agent's grants, or {} if it has none (or no identity)."""
    if not agent_id:
        return {}
    doc = permissions.get_permissions(agent_id)
    return doc.grants if doc else {}


def decide(grants: dict[str, bool], key: str) -> Decision:
    if grants.get(key) is True:
        return Decision(allow=True, reason="granted", key=key)
    if key.startswith("note:") and key.endswith(":read"):
        write_key = key[: -len(":read")] + ":write"
        if grants.get(write_key) is True:
            return Decision(allow=True, reason=f"granted ({write_key} includes read)", key=key)
    if key in grants:
        return Decision(allow=False, reason=f"{key} is turned off for this agent", key=key)
    return Decision(allow=False, reason=f"{key} is not granted to this agent", key=key)


def decide_all(grants: dict[str, bool], keys: list[str]) -> Decision:
    """Allowed only if every key is. Returns the first denial, or the last (most specific) key's grant."""
    decision = Decision(allow=False, reason="no permission keys", key="")
    for key in keys:
        decision = decide(grants, key)
        if not decision.allow:
            return decision
    return decision


def check_permission(agent_id: str, keys: str | list[str]) -> Decision:
    """Blocking (one Firestore read); call it from a thread in async code."""
    return decide_all(load_grants(agent_id), [keys] if isinstance(keys, str) else keys)
