"""Storage models: the Firestore schema (see D9). Every write goes through these.

Only the collections in use so far are defined; the rest arrive in step 5.
"""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserDoc(BaseModel):
    username: str  # lowercase; unique via usernames/{username}
    password_hash: str
    created_at: datetime = Field(default_factory=utcnow)


class PermissionsDoc(BaseModel):
    owner_uid: str
    grants: dict[str, bool] = Field(default_factory=dict)
    updated_by: str | None = None
    updated_at: datetime = Field(default_factory=utcnow)


class Skill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)


class AgentDoc(BaseModel):
    owner_uid: str
    name: str
    description: str
    instructions: str
    model: str | None = None  # None = GEMINI_MODEL default
    skills: list[Skill] = Field(default_factory=list)
    schedule: dict | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class RunDoc(BaseModel):
    owner_uid: str
    agent_id: str
    trigger: Literal["manual", "schedule", "a2a"]
    parent_run_id: str | None = None
    root_run_id: str
    hop_count: int = 0
    input: str
    status: Literal["running", "done", "failed"] = "running"
    output: str | None = None
    error: str | None = None
    step_count: int = 0
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None


class MessageDoc(BaseModel):
    seq: int
    role: Literal["user", "model", "tool"]
    text: str | None = None
    tool_calls: list[dict] | None = None   # [{id, name, args}]
    tool_result: dict | None = None        # {id, name, content, is_error}
    raw: dict | None = None
    ts: datetime = Field(default_factory=utcnow)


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
