"""Test setup. Runs before any project module is imported.

Route tests use the real db/ code against the Firestore emulator, under a throwaway project id
per test session, so they never see or touch dev data (the emulator keeps projects separate).
They are skipped if the emulator isn't running.
"""

import os
import socket
import uuid

import pytest

os.environ["GCP_PROJECT"] = f"test-{uuid.uuid4().hex[:10]}"
os.environ.setdefault("FIRESTORE_EMULATOR_HOST", "localhost:8080")
os.environ["JWT_SECRET"] = "test-jwt-secret-" + "x" * 32
os.environ["REGISTRATION_KEY"] = "test-registration-key"
os.environ["INTERNAL_TOKEN"] = "test-internal-token"


def _emulator_up() -> bool:
    host, _, port = os.environ["FIRESTORE_EMULATOR_HOST"].partition(":")
    try:
        with socket.create_connection((host, int(port or 8080)), timeout=0.5):
            return True
    except OSError:
        return False


@pytest.fixture(scope="session")
def emulator():
    if not _emulator_up():
        pytest.skip("Firestore emulator not running (gcloud emulators firestore start --host-port=localhost:8080)")


@pytest.fixture
def api(emulator):
    from fastapi.testclient import TestClient

    from backend.main import app
    with TestClient(app) as client:  # one event loop for the whole test, so background runs keep going
        yield client


@pytest.fixture
def register(api):
    """register(name) -> auth headers for a new user with a unique username."""
    def _register(name: str = "user") -> dict:
        username = f"{name}-{uuid.uuid4().hex[:6]}"
        resp = api.post("/api/auth/register", json={"username": username, "password": "password123",
                                                    "registration_key": "test-registration-key"})
        assert resp.status_code == 201, resp.text
        return {"Authorization": f"Bearer {resp.json()['token']}"}
    return _register
