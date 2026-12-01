"""Incoming A2A: JSON-RPC SendMessage (A2A 1.0.0 subset). Only the MCP service may call it."""

import hmac
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import ValidationError

from backend import config
from backend.agents import service as agents_service
from backend.runtime import service
from backend.runtime.schemas import (A2AMessage, Artifact, HandoffMetadata, JsonRpcError, JsonRpcRequest,
                                     JsonRpcResponse, Part, SendMessageParams, SendMessageResult, Task,
                                     TaskState, TaskStatus)

router = APIRouter()

MAX_HOPS = 3

# JSON-RPC error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _error(req_id, code: int, message: str) -> JsonRpcResponse:
    return JsonRpcResponse(id=req_id, error=JsonRpcError(code=code, message=message))


def _task(req_id, task_id: str, context_id: str | None, state: TaskState, text: str) -> JsonRpcResponse:
    """A finished task. On success the output is an artifact; otherwise the reason is the status message."""
    part = [Part(text=text)]
    if state == "TASK_STATE_COMPLETED":
        status = TaskStatus(state=state, timestamp=_now())
        artifacts = [Artifact(artifactId=uuid.uuid4().hex, parts=part)]
    else:
        status = TaskStatus(state=state, timestamp=_now(), message=A2AMessage(
            role="ROLE_AGENT", messageId=uuid.uuid4().hex, parts=part, taskId=task_id, contextId=context_id))
        artifacts = None
    return JsonRpcResponse(id=req_id, result=SendMessageResult(
        task=Task(id=task_id, contextId=context_id, status=status, artifacts=artifacts)))


@router.post("/agents/{agent_id}/a2a", response_model=JsonRpcResponse, response_model_exclude_none=True)
async def a2a_send(agent_id: str, request: Request,
                   x_internal_token: str = Header(default="")) -> JsonRpcResponse:
    if not config.INTERNAL_TOKEN or not hmac.compare_digest(x_internal_token, config.INTERNAL_TOKEN):
        raise HTTPException(status_code=401, detail="bad internal token")

    try:
        body = await request.json()
    except ValueError:
        return _error(None, PARSE_ERROR, "Parse error")
    try:
        rpc = JsonRpcRequest.model_validate(body)
    except ValidationError:
        return _error(body.get("id") if isinstance(body, dict) else None, INVALID_REQUEST, "Invalid request")
    if rpc.method != "SendMessage":
        return _error(rpc.id, METHOD_NOT_FOUND, f"Method not found: {rpc.method}")

    try:
        params = SendMessageParams.model_validate(rpc.params)
        meta = HandoffMetadata.model_validate(params.message.metadata or {})
    except ValidationError as e:
        return _error(rpc.id, INVALID_PARAMS, f"Invalid parameters: {e.errors()[0]['loc']} {e.errors()[0]['msg']}")
    text = "\n".join(p.text for p in params.message.parts if p.text)
    if not text:
        return _error(rpc.id, INVALID_PARAMS, "Invalid parameters: message has no text parts")

    agent = await agents_service.get_agent(agent_id)
    if agent is None or agent.owner_uid != meta.owner_uid:
        return _error(rpc.id, INVALID_PARAMS, f"Invalid parameters: unknown agent {agent_id}")

    rejected_id = uuid.uuid4().hex  # rejected tasks never become runs
    if meta.hop_count > MAX_HOPS:
        return _task(rpc.id, rejected_id, meta.root_run_id, "TASK_STATE_REJECTED",
                     f"hop limit reached ({meta.hop_count} > {MAX_HOPS})")
    if meta.skill_id not in {s.id for s in agent.skills}:
        return _task(rpc.id, rejected_id, meta.root_run_id, "TASK_STATE_REJECTED",
                     f"agent {agent_id} has no skill {meta.skill_id!r}")

    try:
        outcome = await service.start_run(service.RunRequest(
            agent_id=agent_id, input=text, trigger="a2a", owner_uid=meta.owner_uid,
            parent_run_id=meta.parent_run_id, root_run_id=meta.root_run_id, hop_count=meta.hop_count))
    except service.AgentNotFound:
        return _error(rpc.id, INVALID_PARAMS, f"Invalid parameters: unknown agent {agent_id}")

    if outcome.status == "done":
        return _task(rpc.id, outcome.run_id, outcome.root_run_id, "TASK_STATE_COMPLETED", outcome.output or "")
    return _task(rpc.id, outcome.run_id, outcome.root_run_id, "TASK_STATE_FAILED", outcome.error or "failed")
