"""check_permission: the one place every tool call and A2A send is decided.

Stub phase (steps 2 to 7): always allow. Step 8 reads grants from Firestore, deny by default.
"""

from dataclasses import dataclass


@dataclass
class Decision:
    allow: bool
    reason: str


def check_permission(agent_id: str, key: str) -> Decision:
    return Decision(allow=True, reason="stub: all tools allowed until step 8")
