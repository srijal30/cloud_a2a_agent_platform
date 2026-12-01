"""notes area: the user's notes. Agents reach them through the MCP service's notes tools, per grant."""

import asyncio

from backend.errors import ApiError, not_found
from backend.notes.schemas import NoteOut
from db import notes
from db.models import NoteDoc


def _out(n: NoteDoc) -> NoteOut:
    return NoteOut(name=n.name, text=n.text, created_at=n.created_at, updated_at=n.updated_at, updated_by=n.updated_by)


async def list_notes(owner_uid: str) -> list[NoteOut]:
    return [_out(n) for n in await asyncio.to_thread(notes.list_notes_by_owner, owner_uid)]


async def create_note(owner_uid: str, name: str, text: str) -> NoteOut:
    note = NoteDoc(owner_uid=owner_uid, name=name, text=text)
    if not await asyncio.to_thread(notes.create_note, note):
        raise ApiError(409, "note_exists", f"you already have a note named {name!r}")
    return _out(note)


async def update_note(owner_uid: str, name: str, text: str) -> NoteOut:
    if not await asyncio.to_thread(notes.set_text, owner_uid, name, text, "user"):
        raise not_found("note not found")
    return _out(await asyncio.to_thread(notes.get_note, owner_uid, name))


async def delete_note(owner_uid: str, name: str) -> None:
    """Grants that mention the note stay but do nothing (the note can't be found)."""
    if await asyncio.to_thread(notes.get_note, owner_uid, name) is None:
        raise not_found("note not found")
    await asyncio.to_thread(notes.delete_note, owner_uid, name)
