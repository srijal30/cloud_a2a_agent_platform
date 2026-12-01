"""agents area routes. /api/agents CRUD arrives in step 5."""

from fastapi import APIRouter, HTTPException

from backend.agents import service
from backend.agents.schemas import AgentCard

router = APIRouter()


@router.get("/agents/{agent_id}/.well-known/agent-card.json", response_model=AgentCard,
            response_model_exclude_none=True)
async def agent_card(agent_id: str) -> AgentCard:
    card = await service.get_agent_card(agent_id)
    if card is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return card
