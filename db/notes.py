"""notes/{owner_uid}__{name}: user-owned notes.

The user creates, edits and deletes them (backend); agents read and write the ones they're granted (MCP service).
Names can't contain '_' and Firestore auto ids (owner uids) are alphanumeric, so document ids can't collide.
"""

import re

from db.client import create_unless_exists, get_client, update_in_transaction, where
from db.models import NoteDoc, utcnow

COLLECTION = "notes"
NAME_PATTERN = r"^[a-z0-9][a-z0-9-]{0,63}$"
MAX_TEXT = 20_000
_NAME_RE = re.compile(NAME_PATTERN)


class NoteTooLong(Exception):
    pass


def valid_name(name: str) -> bool:
    return bool(_NAME_RE.match(name))


def _ref(owner_uid: str, name: str):
    if not valid_name(name):
        raise ValueError("note names are 1-64 lowercase letters, digits or '-', starting with a letter or digit")
    return get_client().collection(COLLECTION).document(f"{owner_uid}__{name}")


def get_note(owner_uid: str, name: str) -> NoteDoc | None:
    snap = _ref(owner_uid, name).get()
    if not snap.exists:
        return None
    note = NoteDoc(**snap.to_dict())
    return note if note.owner_uid == owner_uid and note.name == name else None  # belt and braces


def list_notes_by_owner(owner_uid: str) -> list[NoteDoc]:
    """All of one owner's notes, most recently updated first. Equality filter only, so no composite index."""
    query = where(get_client().collection(COLLECTION), "owner_uid", "==", owner_uid)
    return sorted((NoteDoc(**s.to_dict()) for s in query.stream()), key=lambda n: n.updated_at, reverse=True)


def create_note(note: NoteDoc) -> bool:
    """False if the owner already has a note with that name."""
    if len(note.text) > MAX_TEXT:
        raise NoteTooLong(f"note text is longer than {MAX_TEXT} characters")
    return create_unless_exists(_ref(note.owner_uid, note.name), note.model_dump())


def set_text(owner_uid: str, name: str, text: str, updated_by: str) -> bool:
    """Replaces the text. False if the note doesn't exist."""
    if len(text) > MAX_TEXT:
        raise NoteTooLong(f"note text is longer than {MAX_TEXT} characters")
    fields = {"text": text, "updated_at": utcnow(), "updated_by": updated_by}
    return update_in_transaction(_ref(owner_uid, name), lambda _: fields) is not None


def append_text(owner_uid: str, name: str, text: str, updated_by: str) -> bool:
    """Appends a line (in a transaction, so concurrent appends don't overwrite each other). False if missing."""
    def change(current: dict) -> dict:
        old = current.get("text", "")
        new = f"{old}\n{text}" if old else text
        if len(new) > MAX_TEXT:
            raise NoteTooLong(f"note would be longer than {MAX_TEXT} characters; rewrite it with notes_write")
        return {"text": new, "updated_at": utcnow(), "updated_by": updated_by}
    return update_in_transaction(_ref(owner_uid, name), change) is not None


def delete_note(owner_uid: str, name: str) -> None:
    _ref(owner_uid, name).delete()
