"""The guard every tool call passes through: identity, permission check, event, run.

Plain Python only. server.py adapts this to the MCP library.
"""

import asyncio
import contextvars
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Mapping

from db import events
from db.models import EventDoc
from mcp_server import permissions

log = logging.getLogger(__name__)


@dataclass
class Identity:
    agent_id: str
    run_id: str
    root_run_id: str
    hop_count: int
    owner_uid: str


@dataclass
class ToolOutcome:
    text: str
    is_error: bool = False


_identity: contextvars.ContextVar[Identity] = contextvars.ContextVar("identity")


def current_identity() -> Identity:
    """The calling agent, for tools that need it (notes, send_to_agent)."""
    return _identity.get()


def identity_from_headers(headers: Mapping[str, str]) -> Identity:
    h = {k.lower(): v for k, v in headers.items()}
    run_id = h.get("x-run-id", "")
    try:
        hop_count = int(h.get("x-hop-count", "0"))
    except ValueError:
        hop_count = 0
    return Identity(
        agent_id=h.get("x-agent-id", ""),
        run_id=run_id,
        root_run_id=h.get("x-root-run-id") or run_id,
        hop_count=hop_count,
        owner_uid=h.get("x-owner-uid", ""),
    )


async def _write_event(event: EventDoc) -> None:
    try:
        await asyncio.to_thread(events.add_event, event)
    except Exception:  # a broken audit write must not break the tool call
        log.exception("failed to write event")


async def run_guarded(tool_name: str, keys: str | list[str], fn: Callable[..., Awaitable[Any]],
                      kwargs: dict, headers: Mapping[str, str], kind: str = "mcp") -> ToolOutcome:
    """keys: every permission key the call needs (e.g. the tool's key and the note's key); all must be granted."""
    keys = [keys] if isinstance(keys, str) else keys
    ident = identity_from_headers(headers)
    _identity.set(ident)
    try:
        decision = await asyncio.to_thread(permissions.check_permission, ident.agent_id, keys)
    except Exception as e:  # can't read grants: fail closed
        log.exception("permission check failed")
        decision = permissions.Decision(allow=False, reason=f"permission check failed: {type(e).__name__}",
                                        key=keys[0])
    # The event names the key that decided: the one that failed, or the most specific one granted.
    target = decision.key or keys[-1]

    def event(**fields) -> EventDoc:
        return EventDoc(owner_uid=ident.owner_uid, agent_id=ident.agent_id, run_id=ident.run_id,
                        root_run_id=ident.root_run_id, kind=kind, action=tool_name, target=target, **fields)

    if not decision.allow:
        await _write_event(event(decision="denied", reason=decision.reason))
        return ToolOutcome(json.dumps({"error": "permission_denied", "key": target,
                                       "message": decision.reason}), is_error=True)

    start = time.monotonic()
    try:
        result = await fn(**kwargs)
        outcome = ToolOutcome(result if isinstance(result, str) else json.dumps(result, default=str))
        reason = decision.reason
    except Exception as e:
        outcome = ToolOutcome(json.dumps({"error": "tool_failed", "message": f"{type(e).__name__}: {e}"}),
                              is_error=True)
        reason = f"tool failed: {type(e).__name__}: {e}"
    latency_ms = int((time.monotonic() - start) * 1000)
    await _write_event(event(decision="allowed", reason=reason, latency_ms=latency_ms))
    return outcome
