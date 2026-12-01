"""agents area: agent metadata, permissions (step 5) and Agent Cards."""

import asyncio

from backend import config
from backend.agents.schemas import AgentCard, AgentCardSkill, AgentInterface
from db import agents
from db.models import AgentDoc

A2A_PROTOCOL_VERSION = "1.0"


async def get_agent(agent_id: str) -> AgentDoc | None:
    return await asyncio.to_thread(agents.get_agent, agent_id)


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
