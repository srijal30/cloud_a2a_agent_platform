"""Storage models: the Firestore schema (see D9). Every write goes through these.

Only the collections in use so far are defined; the rest arrive in step 5.
"""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NoteDoc(BaseModel):
    owner_uid: str
    agent_id: str
    key: str
    text: str
    updated_at: datetime = Field(default_factory=utcnow)


class EventDoc(BaseModel):
    ts: datetime = Field(default_factory=utcnow)
    owner_uid: str
    agent_id: str
    run_id: str
    root_run_id: str
    kind: Literal["mcp", "a2a", "agent", "scheduler"]
    action: str
    target: str | None = None
    decision: Literal["allowed", "denied"] | None = None
    reason: str | None = None
    latency_ms: int | None = None
