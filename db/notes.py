"""notes/{owner_uid}__{agent_id}__{key}. Written by the MCP service only."""

from db.client import get_client
from db.models import NoteDoc

COLLECTION = "notes"


def _doc_id(owner_uid: str, agent_id: str, key: str) -> str:
    return f"{owner_uid}__{agent_id}__{key}"


def get_note(owner_uid: str, agent_id: str, key: str) -> NoteDoc | None:
    snap = get_client().collection(COLLECTION).document(_doc_id(owner_uid, agent_id, key)).get()
    return NoteDoc(**snap.to_dict()) if snap.exists else None


def put_note(note: NoteDoc) -> None:
    get_client().collection(COLLECTION).document(
        _doc_id(note.owner_uid, note.agent_id, note.key)).set(note.model_dump())
