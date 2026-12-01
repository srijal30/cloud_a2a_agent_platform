"""API models for the runtime area. A2A models follow the A2A 1.0.0 JSON-RPC binding (subset)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# --- Runs, messages, events (frontend API) ---


class RunCreate(BaseModel):
    input: str = Field(min_length=1, max_length=20_000, description="The task for the agent.")


class RunStarted(BaseModel):
    run_id: str
    root_run_id: str


class RunOut(BaseModel):
    id: str
    agent_id: str
    trigger: Literal["manual", "schedule", "a2a"]
    parent_run_id: str | None
    root_run_id: str
    hop_count: int
    input: str
    status: Literal["running", "done", "failed"]
    output: str | None
    error: str | None
    step_count: int
    started_at: datetime
    finished_at: datetime | None


class MessageOut(BaseModel):
    seq: int
    role: Literal["user", "model", "tool"]
    text: str | None
    tool_calls: list[dict] | None = Field(description="Model turns: [{id, name, args}].")
    tool_result: dict | None = Field(description="Tool turns: {id, name, content, is_error}.")
    ts: datetime


class EventOut(BaseModel):
    id: str
    ts: datetime
    agent_id: str
    run_id: str
    root_run_id: str
    kind: Literal["mcp", "a2a", "agent", "scheduler"]
    action: str
    target: str | None
    decision: Literal["allowed", "denied"] | None
    reason: str | None
    latency_ms: int | None


class EventsOut(BaseModel):
    root_status: Literal["running", "done", "failed"] = Field(
        description="Status of the workflow's first run. Stop polling when it isn't 'running'.")
    events: list[EventOut]


# --- A2A objects ---


class Part(BaseModel):
    text: str | None = None


class A2AMessage(BaseModel):
    role: Literal["ROLE_USER", "ROLE_AGENT"]
    messageId: str
    parts: list[Part]
    contextId: str | None = None
    taskId: str | None = None
    metadata: dict[str, Any] | None = None


class SendMessageParams(BaseModel):
    message: A2AMessage
    configuration: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None


class HandoffMetadata(BaseModel):
    """Our keys in message.metadata, set by the MCP service's send_to_agent."""
    skill_id: str
    owner_uid: str
    hop_count: int
    parent_run_id: str | None = None
    root_run_id: str | None = None


TaskState = Literal["TASK_STATE_COMPLETED", "TASK_STATE_FAILED", "TASK_STATE_REJECTED"]


class TaskStatus(BaseModel):
    state: TaskState
    message: A2AMessage | None = None
    timestamp: str


class Artifact(BaseModel):
    artifactId: str
    parts: list[Part]


class Task(BaseModel):
    id: str
    contextId: str | None = None
    status: TaskStatus
    artifacts: list[Artifact] | None = None


class SendMessageResult(BaseModel):
    task: Task


# --- JSON-RPC envelope ---


class JsonRpcRequest(BaseModel):
    jsonrpc: Literal["2.0"]
    id: str | int | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class JsonRpcError(BaseModel):
    code: int
    message: str


class JsonRpcResponse(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int | None = None
    result: SendMessageResult | None = None
    error: JsonRpcError | None = None
