"""The only file that imports google-cloud-firestore.

Uses the emulator automatically when FIRESTORE_EMULATOR_HOST is set.
"""

import os

from google.cloud import firestore

_client: firestore.Client | None = None


def get_client() -> firestore.Client:
    global _client
    if _client is None:
        _client = firestore.Client(project=os.environ.get("GCP_PROJECT") or "demo-project")
    return _client
