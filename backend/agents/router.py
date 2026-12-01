"""agents area routes: /api/agents, permissions, tools, and the public Agent Card."""

from fastapi import APIRouter, Depends, HTTPException, Response

from backend.agents import service
from backend.agents.schemas import (AgentCard, AgentCreate, AgentOut, AgentUpdate, GrantSet, PermissionsOut,
                                    PermissionsReplace, ToolOut)
from backend.deps import CurrentUser, current_user

router = APIRouter()
api = APIRouter(prefix="/api")


@api.get("/agents", response_model=list[AgentOut])
async def list_agents(user: CurrentUser = Depends(current_user)) -> list[AgentOut]:
    return await service.list_agents(user.uid)


@api.post("/agents", response_model=AgentOut, status_code=201)
async def create_agent(body: AgentCreate, user: CurrentUser = Depends(current_user)) -> AgentOut:
    return await service.create_agent(user.uid, body)


@api.get("/agents/{agent_id}", response_model=AgentOut)
async def get_agent(agent_id: str, user: CurrentUser = Depends(current_user)) -> AgentOut:
    return await service.get_owned_agent(user.uid, agent_id)


@api.patch("/agents/{agent_id}", response_model=AgentOut)
async def update_agent(agent_id: str, body: AgentUpdate, user: CurrentUser = Depends(current_user)) -> AgentOut:
    return await service.update_agent(user.uid, agent_id, body)


@api.delete("/agents/{agent_id}", status_code=204)
async def delete_agent(agent_id: str, user: CurrentUser = Depends(current_user)) -> Response:
    await service.delete_agent(user.uid, agent_id)
    return Response(status_code=204)


@api.get("/agents/{agent_id}/permissions", response_model=PermissionsOut)
async def get_permissions(agent_id: str, user: CurrentUser = Depends(current_user)) -> PermissionsOut:
    return await service.get_permissions(user.uid, agent_id)


@api.put("/agents/{agent_id}/permissions", response_model=PermissionsOut)
async def replace_permissions(agent_id: str, body: PermissionsReplace,
                              user: CurrentUser = Depends(current_user)) -> PermissionsOut:
    return await service.replace_permissions(user.uid, agent_id, body.grants)


@api.patch("/agents/{agent_id}/permissions", response_model=PermissionsOut)
async def set_grant(agent_id: str, body: GrantSet, user: CurrentUser = Depends(current_user)) -> PermissionsOut:
    return await service.set_grant(user.uid, agent_id, body.key, body.value)


@api.get("/tools", response_model=list[ToolOut])
async def list_tools(user: CurrentUser = Depends(current_user)) -> list[ToolOut]:
    return await service.list_tools(user.uid)


@router.get("/agents/{agent_id}/.well-known/agent-card.json", response_model=AgentCard,
            response_model_exclude_none=True)
async def agent_card(agent_id: str) -> AgentCard:
    card = await service.get_agent_card(agent_id)
    if card is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return card


router.include_router(api)
