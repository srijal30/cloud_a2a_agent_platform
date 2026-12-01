"""runtime area routes: start a run, read runs, messages and events."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from backend.deps import CurrentUser, current_user
from backend.errors import not_found
from backend.runtime import service
from backend.runtime.schemas import EventsOut, MessageOut, RunCreate, RunOut, RunStarted

router = APIRouter(prefix="/api")


@router.post("/agents/{agent_id}/runs", response_model=RunStarted, status_code=202)
async def start_run(agent_id: str, body: RunCreate, user: CurrentUser = Depends(current_user)) -> RunStarted:
    try:
        return await service.start_run_in_background(service.RunRequest(
            agent_id=agent_id, input=body.input, trigger="manual", owner_uid=user.uid))
    except service.AgentNotFound:
        raise not_found("agent not found") from None


@router.get("/runs", response_model=list[RunOut])
async def list_runs(root_run_id: str = Query(min_length=1), user: CurrentUser = Depends(current_user)) -> list[RunOut]:
    return await service.list_runs(user.uid, root_run_id)


@router.get("/runs/{run_id}", response_model=RunOut)
async def get_run(run_id: str, user: CurrentUser = Depends(current_user)) -> RunOut:
    return await service.get_run(user.uid, run_id)


@router.get("/runs/{run_id}/messages", response_model=list[MessageOut])
async def list_messages(run_id: str, user: CurrentUser = Depends(current_user)) -> list[MessageOut]:
    return await service.list_messages(user.uid, run_id)


@router.get("/events", response_model=EventsOut)
async def list_events(root_run_id: str = Query(min_length=1), after: datetime | None = None,
                      user: CurrentUser = Depends(current_user)) -> EventsOut:
    return await service.list_events(user.uid, root_run_id, after)
