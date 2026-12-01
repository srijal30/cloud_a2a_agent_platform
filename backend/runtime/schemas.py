"""API models for the runtime area. A2A models follow the A2A 1.0.0 JSON-RPC binding (subset)."""

from typing import Any, Literal

from pydantic import BaseModel, Field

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
