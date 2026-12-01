"""agents area: agent metadata, permissions and Agent Cards.

Ownership: every function that takes owner_uid treats another user's agent as not found.
"""

import asyncio
import re

from backend import config
from backend.agents.schemas import (AgentCard, AgentCardSkill, AgentCreate, AgentInterface, AgentOut, AgentUpdate,
                                    PERMISSION_KEY_PATTERN, PermissionsOut, SkillIn, ToolOut)
from backend.errors import ApiError, not_found
from db import agents, permissions
from db.models import AgentDoc, PermissionsDoc, Skill, utcnow

A2A_PROTOCOL_VERSION = "1.0"
_KEY_RE = re.compile(PERMISSION_KEY_PATTERN)


def _out(agent_id: str, agent: AgentDoc) -> AgentOut:
    return AgentOut(id=agent_id, name=agent.name, description=agent.description, instructions=agent.instructions,
                    model=agent.model, skills=[SkillIn(**s.model_dump()) for s in agent.skills],
                    created_at=agent.created_at, updated_at=agent.updated_at)


async def get_agent(agent_id: str) -> AgentDoc | None:
    """No ownership check: for the runtime and A2A, which check owner_uid themselves."""
    return await asyncio.to_thread(agents.get_agent, agent_id)


async def _owned(owner_uid: str, agent_id: str) -> AgentDoc:
    agent = await get_agent(agent_id)
    if agent is None or agent.owner_uid != owner_uid:
        raise not_found("agent not found")
    return agent


# --- Agents ---


async def list_agents(owner_uid: str) -> list[AgentOut]:
    return [_out(aid, a) for aid, a in await asyncio.to_thread(agents.list_agents_by_owner, owner_uid)]


async def get_owned_agent(owner_uid: str, agent_id: str) -> AgentOut:
    return _out(agent_id, await _owned(owner_uid, agent_id))


async def create_agent(owner_uid: str, body: AgentCreate) -> AgentOut:
    doc = AgentDoc(owner_uid=owner_uid, name=body.name, description=body.description,
                   instructions=body.instructions, model=body.model,
                   skills=[Skill(**s.model_dump()) for s in body.skills])
    agent_id = await asyncio.to_thread(agents.create_agent, doc)
    # A new agent is granted nothing.
    await asyncio.to_thread(permissions.replace_permissions, agent_id,
                            PermissionsDoc(owner_uid=owner_uid, updated_by=owner_uid))
    return _out(agent_id, doc)


async def update_agent(owner_uid: str, agent_id: str, body: AgentUpdate) -> AgentOut:
    await _owned(owner_uid, agent_id)
    fields = body.model_dump(exclude_unset=True)
    if fields:
        await asyncio.to_thread(agents.update_agent, agent_id, fields)
    return await get_owned_agent(owner_uid, agent_id)


async def delete_agent(owner_uid: str, agent_id: str) -> None:
    await _owned(owner_uid, agent_id)
    await asyncio.to_thread(agents.delete_agent, agent_id)
    await asyncio.to_thread(permissions.delete_permissions, agent_id)


# --- Permissions ---


def _perm_out(agent_id: str, doc: PermissionsDoc | None) -> PermissionsOut:
    if doc is None:
        return PermissionsOut(agent_id=agent_id, grants={}, updated_by=None, updated_at=None)
    return PermissionsOut(agent_id=agent_id, grants=doc.grants, updated_by=doc.updated_by, updated_at=doc.updated_at)


async def get_permissions(owner_uid: str, agent_id: str) -> PermissionsOut:
    await _owned(owner_uid, agent_id)
    return _perm_out(agent_id, await asyncio.to_thread(permissions.get_permissions, agent_id))


async def replace_permissions(owner_uid: str, agent_id: str, grants: dict[str, bool]) -> PermissionsOut:
    await _owned(owner_uid, agent_id)
    bad = [k for k in grants if not _KEY_RE.match(k)]
    if bad:
        raise ApiError(422, "validation_error", f"invalid permission key: {bad[0]}")
    doc = PermissionsDoc(owner_uid=owner_uid, grants=grants, updated_by=owner_uid, updated_at=utcnow())
    await asyncio.to_thread(permissions.replace_permissions, agent_id, doc)
    return _perm_out(agent_id, doc)


async def set_grant(owner_uid: str, agent_id: str, key: str, value: bool) -> PermissionsOut:
    await _owned(owner_uid, agent_id)
    await asyncio.to_thread(permissions.set_grant, agent_id, owner_uid, key, value, owner_uid)
    return _perm_out(agent_id, await asyncio.to_thread(permissions.get_permissions, agent_id))


# --- Tools ---


async def list_tools(owner_uid: str) -> list[ToolOut]:
    from backend.runtime import service as runtime_service  # runtime owns the MCP client

    specs = await runtime_service.list_tools(owner_uid)
    return [ToolOut(name=t.name, description=t.description, input_schema=t.input_schema,
                    permission_key=None if t.name == "send_to_agent" else f"mcp:{t.name}")
            for t in specs]


# --- A2A Agent Card ---


def a2a_url(agent_id: str) -> str:
    return f"{config.AGENTS_URL}/agents/{agent_id}/a2a"


async def get_agent_card(agent_id: str) -> AgentCard | None:
    agent = await get_agent(agent_id)
    if agent is None:
        return None
    return AgentCard(
        name=agent.name,
        description=agent.description,
        supportedInterfaces=[AgentInterface(url=a2a_url(agent_id), protocolBinding="JSONRPC",
                                            protocolVersion=A2A_PROTOCOL_VERSION)],
        version="0.1.0",
        skills=[AgentCardSkill(id=s.id, name=s.name, description=s.description, tags=s.tags)
                for s in agent.skills],
    )
