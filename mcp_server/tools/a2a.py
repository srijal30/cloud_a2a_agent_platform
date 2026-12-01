"""Agent-to-agent tools.

list_agents: which agents (and skills) the caller may hand work to.
send_to_agent: hand work to another agent over A2A (JSON-RPC SendMessage, A2A 1.0.0 subset).
    Permission key a2a:<agent_id>:<skill_id>, checked by the guard before this runs.
"""

import asyncio
import re
import uuid

import httpx

from db import agents
from mcp_server import config, permissions
from mcp_server.guard import current_identity

TIMEOUT = httpx.Timeout(600.0, connect=10.0)  # the other agent runs a whole loop before replying
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def permission_key(args: dict) -> str:
    return f"a2a:{args.get('agent_id', '')}:{args.get('skill_id', '')}"


def _texts(parts: list[dict]) -> str:
    return "\n".join(p["text"] for p in parts if p.get("text"))


async def list_agents() -> list[dict]:
    """List the other agents you can hand work to with send_to_agent: their agent_id, name,
    description and skills. Only skills you are allowed to use are shown."""
    ident = current_identity()
    found = await asyncio.to_thread(agents.list_agents_by_owner, ident.owner_uid)
    grants = await asyncio.to_thread(permissions.load_grants, ident.agent_id)  # one read for all skills
    out = []
    for agent_id, agent in found:
        if agent_id == ident.agent_id:
            continue
        skills = [{"id": s.id, "name": s.name, "description": s.description} for s in agent.skills
                  if permissions.decide(grants, f"a2a:{agent_id}:{s.id}").allow]
        if skills:
            out.append({"agent_id": agent_id, "name": agent.name, "description": agent.description,
                        "skills": skills})
    return out


async def send_to_agent(agent_id: str, skill_id: str, message: str) -> dict:
    """Ask another agent to do a task using one of its skills (find them with list_agents).
    Put everything the other agent needs in the message; it cannot see your conversation.
    Waits for it to finish and returns {reply}."""
    if not _ID_RE.match(agent_id) or not _ID_RE.match(skill_id):
        raise ValueError("agent_id and skill_id must be letters, digits, '_' or '-'")
    ident = current_identity()
    body = {
        "jsonrpc": "2.0", "id": uuid.uuid4().hex, "method": "SendMessage",
        "params": {"message": {
            "role": "ROLE_USER", "messageId": uuid.uuid4().hex, "parts": [{"text": message}],
            "metadata": {"skill_id": skill_id, "owner_uid": ident.owner_uid, "hop_count": ident.hop_count + 1,
                         "parent_run_id": ident.run_id, "root_run_id": ident.root_run_id},
        }},
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = await client.post(f"{config.AGENTS_URL}/agents/{agent_id}/a2a", json=body,
                                 headers={"X-Internal-Token": config.INTERNAL_TOKEN, "A2A-Version": "1.0"})
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"A2A error {data['error']['code']}: {data['error']['message']}")

    task = data["result"]["task"]
    state = task["status"]["state"]
    if state != "TASK_STATE_COMPLETED":
        reason = _texts((task["status"].get("message") or {}).get("parts", []))
        raise RuntimeError(f"agent {agent_id} returned {state}: {reason}")
    reply = "\n".join(_texts(a["parts"]) for a in task.get("artifacts") or [])
    return {"reply": reply, "task_id": task["id"]}
