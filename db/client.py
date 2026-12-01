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


def commit_unless_exists(batch) -> bool:
    """Commits a write batch. Returns False, writing nothing, if a create() in it hit an existing doc."""
    try:
        batch.commit()
        return True
    except AlreadyExists:
        return False
