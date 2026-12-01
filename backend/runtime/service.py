"""start_run(): the one entry point for running an agent (CLI, A2A, and later the Run button and scheduler)."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Callable, Literal

from backend import config
from backend.agents import service as agents_service
from backend.runtime.llm.base import Message
from backend.runtime.llm.gemini import GeminiLLM
from backend.runtime.loop import Agent, RunContext, run_agent
from backend.runtime.mcp_client import McpTools, RunIdentity
from db import events, runs
from db.models import EventDoc, MessageDoc, RunDoc

log = logging.getLogger(__name__)

RUN_TIMEOUT_S = 600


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


async def start_run(req: RunRequest, on_message: Callable[[Message], None] | None = None) -> RunOutcome:
    """Runs the agent to completion and returns the outcome. Never raises for a failed run,
    only for an agent that doesn't exist or belongs to someone else."""
    agent = await agents_service.get_agent(req.agent_id)
    if agent is None or agent.owner_uid != req.owner_uid:
        raise AgentNotFound(req.agent_id)

    run_id = await asyncio.to_thread(runs.new_run_id)
    root_run_id = req.root_run_id or run_id
    await asyncio.to_thread(runs.create_run, run_id, RunDoc(
        owner_uid=req.owner_uid, agent_id=req.agent_id, trigger=req.trigger, parent_run_id=req.parent_run_id,
        root_run_id=root_run_id, hop_count=req.hop_count, input=req.input))
    await asyncio.to_thread(_event, req, run_id, root_run_id, "run_started")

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
    llm = GeminiLLM(api_key=config.GEMINI_API_KEY, model=agent.model or config.GEMINI_MODEL)
    try:
        async with McpTools(config.MCP_URL, config.INTERNAL_TOKEN, ident) as tools:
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
