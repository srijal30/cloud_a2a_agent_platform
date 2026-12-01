"""users/{uid}, plus usernames/{username} -> {uid} to keep usernames unique. Written by the backend only."""

from db.client import commit_unless_exists, get_client
from db.models import UserDoc

USERS = "users"
USERNAMES = "usernames"


def create_user(user: UserDoc) -> str | None:
    """Creates the user and claims the username in one batch. Returns the new uid, or None if the name is taken."""
    client = get_client()
    user_ref = client.collection(USERS).document()
    batch = client.batch()
    batch.create(client.collection(USERNAMES).document(user.username), {"uid": user_ref.id})
    batch.set(user_ref, user.model_dump())
    return user_ref.id if commit_unless_exists(batch) else None


def get_user(uid: str) -> UserDoc | None:
    snap = get_client().collection(USERS).document(uid).get()
    return UserDoc(**snap.to_dict()) if snap.exists else None


def get_user_by_username(username: str) -> tuple[str, UserDoc] | None:
    claim = get_client().collection(USERNAMES).document(username).get()
    if not claim.exists:
        return None
    uid = claim.to_dict()["uid"]
    user = get_user(uid)
    return (uid, user) if user else None
