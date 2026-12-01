"""runtime area: starting runs (CLI, A2A, the Run button, later the scheduler) and reading them back."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Literal

from backend import config
from backend.agents import service as agents_service
from backend.errors import not_found
from backend.runtime.llm.base import Message, ToolSpec
from backend.runtime.llm.gemini import GeminiLLM
from backend.runtime.loop import Agent, RunContext, run_agent
from backend.runtime.mcp_client import McpTools, RunIdentity
from backend.runtime.schemas import EventOut, EventsOut, MessageOut, RunOut, RunStarted
from db import events, runs
from db.models import AgentDoc, EventDoc, MessageDoc, RunDoc, utcnow

log = logging.getLogger(__name__)

RUN_TIMEOUT_S = 600
# A run still "running" this long after it started was interrupted (crash, redeploy): report it failed.
STALE_AFTER = timedelta(seconds=RUN_TIMEOUT_S + 120)

_background: set[asyncio.Task] = set()  # keeps background runs from being garbage-collected


class AgentNotFound(Exception):
    pass


@dataclass
class RunRequest:
    agent_id: str
    input: str
    trigger: Literal["manual", "schedule", "a2a"]
    owner_uid: str
    parent_run_id: str | None = None
    root_run_id: str | None = None  # None = this run starts a new chain
    hop_count: int = 0


@dataclass
class RunOutcome:
    run_id: str
    root_run_id: str
    status: Literal["done", "failed"]
    output: str | None
    error: str | None


@dataclass
class _Created:
    run_id: str
    root_run_id: str
    agent: AgentDoc


def _to_doc(seq: int, msg: Message) -> MessageDoc:
    return MessageDoc(
        seq=seq, role=msg.role, text=msg.text, raw=msg.raw,
        tool_calls=[{"id": c.id, "name": c.name, "args": c.args} for c in msg.tool_calls] or None,
        tool_result=(vars(msg.tool_result).copy() if msg.tool_result else None),
    )


def _event(req: RunRequest, run_id: str, root_run_id: str, action: str, reason: str | None = None) -> None:
    try:
        events.add_event(EventDoc(owner_uid=req.owner_uid, agent_id=req.agent_id, run_id=run_id,
                                  root_run_id=root_run_id, kind="agent", action=action, reason=reason))
    except Exception:
        log.exception("failed to write event")


def make_llm(model: str) -> GeminiLLM:
    if config.GEMINI_BACKEND == "vertex":
        return GeminiLLM(model, vertex_project=config.GCP_PROJECT, vertex_location=config.GEMINI_LOCATION)
    return GeminiLLM(model, api_key=config.GEMINI_API_KEY)


async def list_tools(owner_uid: str) -> list[ToolSpec]:
    """The MCP service's tool list, for permission toggles. Listing isn't permission-checked."""
    ident = RunIdentity(agent_id="", run_id="", root_run_id="", hop_count=0, owner_uid=owner_uid)
    async with McpTools(config.MCP_URL, config.INTERNAL_TOKEN, ident, google_auth=config.MCP_AUTH == "google") as tools:
        return await tools.list_tools()


# --- Starting runs ---


async def _create_run(req: RunRequest) -> _Created:
    agent = await agents_service.get_agent(req.agent_id)
    if agent is None or agent.owner_uid != req.owner_uid:
        raise AgentNotFound(req.agent_id)
    run_id = await asyncio.to_thread(runs.new_run_id)
    root_run_id = req.root_run_id or run_id
    await asyncio.to_thread(runs.create_run, run_id, RunDoc(
        owner_uid=req.owner_uid, agent_id=req.agent_id, trigger=req.trigger, parent_run_id=req.parent_run_id,
        root_run_id=root_run_id, hop_count=req.hop_count, input=req.input))
    await asyncio.to_thread(_event, req, run_id, root_run_id, "run_started")
    return _Created(run_id, root_run_id, agent)


async def _execute_run(req: RunRequest, created: _Created,
                       on_message: Callable[[Message], None] | None = None) -> RunOutcome:
    run_id, root_run_id, agent = created.run_id, created.root_run_id, created.agent
    seq = 0
    steps = 0

    def save_message(msg: Message) -> None:
        nonlocal seq, steps
        runs.add_message(run_id, _to_doc(seq, msg))
        seq += 1
        steps += msg.role == "model"
        if on_message:
            on_message(msg)

    ident = RunIdentity(agent_id=req.agent_id, run_id=run_id, root_run_id=root_run_id,
                        hop_count=req.hop_count, owner_uid=req.owner_uid)
    try:
        llm = make_llm(agent.model or config.GEMINI_MODEL)
        async with McpTools(config.MCP_URL, config.INTERNAL_TOKEN, ident, google_auth=config.MCP_AUTH == "google") as tools:
            output = await asyncio.wait_for(
                run_agent(Agent(agent.name, agent.instructions), req.input, llm, tools,
                          RunContext(run_id=run_id, save_message=save_message)),
                timeout=RUN_TIMEOUT_S)
        outcome = RunOutcome(run_id, root_run_id, "done", output, None)
    except Exception as e:
        log.exception("run %s failed", run_id)
        error = "timeout" if isinstance(e, TimeoutError) else f"{type(e).__name__}: {e}"
        outcome = RunOutcome(run_id, root_run_id, "failed", None, error)

    await asyncio.to_thread(runs.finish_run, run_id, outcome.status, outcome.output, outcome.error, steps)
    await asyncio.to_thread(_event, req, run_id, root_run_id,
                            "run_done" if outcome.status == "done" else "run_failed", outcome.error)
    return outcome


async def start_run(req: RunRequest, on_message: Callable[[Message], None] | None = None) -> RunOutcome:
    """Runs the agent to completion and returns the outcome (CLI and A2A). Never raises for a failed
    run, only AgentNotFound for an agent that doesn't exist or belongs to someone else."""
    return await _execute_run(req, await _create_run(req), on_message)


async def start_run_in_background(req: RunRequest) -> RunStarted:
    """Creates the run, starts it as a background task, and returns at once (the Run button).
    On Cloud Run this needs --no-cpu-throttling, or the task loses CPU once the request ends."""
    created = await _create_run(req)
    task = asyncio.create_task(_execute_run(req, created))
    _background.add(task)
    task.add_done_callback(_background.discard)
    return RunStarted(run_id=created.run_id, root_run_id=created.root_run_id)


# --- Reading runs ---


def _run_out(run_id: str, run: RunDoc) -> RunOut:
    if run.status == "running" and utcnow() - run.started_at > STALE_AFTER:
        run = run.model_copy(update={"status": "failed", "error": "interrupted (the server stopped mid-run)"})
        runs.finish_run(run_id, "failed", None, run.error, run.step_count)
    return RunOut(id=run_id, **run.model_dump(exclude={"owner_uid"}))


async def _owned_run(owner_uid: str, run_id: str) -> RunDoc:
    run = await asyncio.to_thread(runs.get_run, run_id)
    if run is None or run.owner_uid != owner_uid:
        raise not_found("run not found")
    return run


async def get_run(owner_uid: str, run_id: str) -> RunOut:
    run = await _owned_run(owner_uid, run_id)
    return await asyncio.to_thread(_run_out, run_id, run)


async def list_runs(owner_uid: str, root_run_id: str) -> list[RunOut]:
    found = await asyncio.to_thread(runs.list_runs_by_root, owner_uid, root_run_id)
    return [await asyncio.to_thread(_run_out, rid, run) for rid, run in found]


async def list_messages(owner_uid: str, run_id: str) -> list[MessageOut]:
    await _owned_run(owner_uid, run_id)
    msgs = await asyncio.to_thread(runs.list_messages, run_id)
    return [MessageOut(**m.model_dump(exclude={"raw"})) for m in msgs]


async def list_recent_runs(owner_uid: str, limit: int, before: datetime | None, agent_id: str | None) -> list[RunOut]:
    found = await asyncio.to_thread(runs.list_recent_runs, owner_uid, limit, before, agent_id)
    return [await asyncio.to_thread(_run_out, rid, run) for rid, run in found]


async def list_recent_events(owner_uid: str, limit: int, before: datetime | None) -> list[EventOut]:
    found = await asyncio.to_thread(events.list_recent_events, owner_uid, limit, before)
    return [EventOut(id=eid, **e.model_dump(exclude={"owner_uid"})) for eid, e in found]


async def list_events(owner_uid: str, root_run_id: str, after: datetime | None) -> EventsOut:
    root = await get_run(owner_uid, root_run_id)  # 404 unless it's the caller's workflow
    found = await asyncio.to_thread(events.list_events_by_root, owner_uid, root_run_id, after)
    return EventsOut(root_status=root.status,
                     events=[EventOut(id=eid, **e.model_dump(exclude={"owner_uid"})) for eid, e in found])
