"""The only file that imports google-cloud-firestore (and its google.api_core errors).

Uses the emulator automatically when FIRESTORE_EMULATOR_HOST is set.
"""

import os

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

_client: firestore.Client | None = None


def get_client() -> firestore.Client:
    global _client
    if _client is None:
        _client = firestore.Client(project=os.environ.get("GCP_PROJECT") or "demo-project")
    return _client


def where(query, field: str, op: str, value):
    """query.where(field op value), e.g. where(collection, "owner_uid", "==", uid)."""
    return query.where(filter=FieldFilter(field, op, value))


def newest_first(query, field: str, limit: int, before=None):
    """Order by field descending, optionally only values < before (paging), take limit.
    Combined with an equality filter this needs a composite index (firestore.indexes.json)."""
    if before is not None:
        query = query.where(filter=FieldFilter(field, "<", before))
    return query.order_by(field, direction=firestore.Query.DESCENDING).limit(limit)


def create_unless_exists(ref, data: dict) -> bool:
    """Creates the document. Returns False, writing nothing, if it already exists."""
    try:
        ref.create(data)
        return True
    except AlreadyExists:
        return False


def update_in_transaction(ref, change) -> dict | None:
    """Read-modify-write in a transaction: change(current_dict) returns the fields to update.
    Returns the updated fields, or None if the document doesn't exist."""
    @firestore.transactional
    def run(transaction):
        snap = ref.get(transaction=transaction)
        if not snap.exists:
            return None
        fields = change(snap.to_dict())
        transaction.update(ref, fields)
        return fields
    return run(get_client().transaction())


def commit_unless_exists(batch) -> bool:
    """Commits a write batch. Returns False, writing nothing, if a create() in it hit an existing doc."""
    try:
        batch.commit()
        return True
    except AlreadyExists:
        return False
