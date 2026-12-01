"""notes area routes: the user's notes."""

from fastapi import APIRouter, Depends, Path, Response

from backend.deps import CurrentUser, current_user
from backend.notes import service
from backend.notes.schemas import NoteCreate, NoteOut, NoteUpdate
from db.notes import NAME_PATTERN

router = APIRouter(prefix="/api")
NoteName = Path(pattern=NAME_PATTERN)


@router.get("/notes", response_model=list[NoteOut])
async def list_notes(user: CurrentUser = Depends(current_user)) -> list[NoteOut]:
    return await service.list_notes(user.uid)


@router.post("/notes", response_model=NoteOut, status_code=201)
async def create_note(body: NoteCreate, user: CurrentUser = Depends(current_user)) -> NoteOut:
    return await service.create_note(user.uid, body.name, body.text)


@router.patch("/notes/{name}", response_model=NoteOut)
async def update_note(body: NoteUpdate, name: str = NoteName, user: CurrentUser = Depends(current_user)) -> NoteOut:
    return await service.update_note(user.uid, name, body.text)


@router.delete("/notes/{name}", status_code=204)
async def delete_note(name: str = NoteName, user: CurrentUser = Depends(current_user)) -> Response:
    await service.delete_note(user.uid, name)
    return Response(status_code=204)
