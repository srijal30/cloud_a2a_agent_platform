"""permissions/{agent_id}: grants map. Written by the backend, read by the MCP service. A missing key means denied."""

from db.client import get_client
from db.models import PermissionsDoc, utcnow

COLLECTION = "permissions"


def get_permissions(agent_id: str) -> PermissionsDoc | None:
    snap = get_client().collection(COLLECTION).document(agent_id).get()
    return PermissionsDoc(**snap.to_dict()) if snap.exists else None


def replace_permissions(agent_id: str, doc: PermissionsDoc) -> None:
    get_client().collection(COLLECTION).document(agent_id).set(doc.model_dump())


def set_grant(agent_id: str, owner_uid: str, key: str, value: bool, updated_by: str) -> None:
    """Changes one grant without touching the others (merge only updates the given map entries)."""
    get_client().collection(COLLECTION).document(agent_id).set(
        {"owner_uid": owner_uid, "grants": {key: value}, "updated_by": updated_by, "updated_at": utcnow()},
        merge=True)


def delete_permissions(agent_id: str) -> None:
    get_client().collection(COLLECTION).document(agent_id).delete()
