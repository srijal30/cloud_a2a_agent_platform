"""notes_read and notes_write: an agent's long-term memory, scoped to its owner and agent id."""

import asyncio
import re

from db import notes
from db.models import NoteDoc
from mcp_server.guard import current_identity

_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
MAX_NOTE_CHARS = 20_000


def _check_key(key: str) -> None:
    if not _KEY_RE.match(key):
        raise ValueError("key must be 1-100 characters of letters, digits, '_', '.' or '-'")


async def notes_read(key: str) -> dict:
    """Read a saved note by key. Returns {key, text}, or {key, found: false} if there is no such note."""
    _check_key(key)
    ident = current_identity()
    note = await asyncio.to_thread(notes.get_note, ident.owner_uid, ident.agent_id, key)
    return {"key": key, "text": note.text} if note else {"key": key, "found": False}


async def notes_write(key: str, text: str) -> dict:
    """Save a note under a key, replacing any note with the same key. Use it to remember things across runs."""
    _check_key(key)
    if len(text) > MAX_NOTE_CHARS:
        raise ValueError(f"text is longer than {MAX_NOTE_CHARS} characters")
    ident = current_identity()
    await asyncio.to_thread(notes.put_note, NoteDoc(owner_uid=ident.owner_uid, agent_id=ident.agent_id,
                                                    key=key, text=text))
    return {"key": key}
