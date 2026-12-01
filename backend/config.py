"""Backend configuration, read from environment variables (and a local .env file if present)."""

import os
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader for local dev. Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# GEMINI_BACKEND=vertex (cloud): Vertex AI as the service account, no key. Empty (local default): GEMINI_API_KEY.
GEMINI_BACKEND = os.environ.get("GEMINI_BACKEND", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_LOCATION = os.environ.get("GEMINI_LOCATION", "global")  # gemini-3.5-flash-lite is only on Vertex's global endpoint
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
GCP_PROJECT = os.environ.get("GCP_PROJECT", "")
MCP_URL = os.environ.get("MCP_URL", "http://localhost:8001/mcp")
AGENTS_URL = os.environ.get("AGENTS_URL", "http://localhost:8000").rstrip("/")
# "google" on Cloud Run: send a Google ID token to the (private) MCP service. Empty locally.
MCP_AUTH = os.environ.get("MCP_AUTH", "")
INTERNAL_TOKEN = os.environ.get("INTERNAL_TOKEN", "")
JWT_SECRET = os.environ.get("JWT_SECRET", "")
TOKEN_TTL_S = 12 * 3600
# Shared with trusted people so they can register. Empty = registration closed. Changing it
# doesn't affect existing users, who log in with username and password only.
REGISTRATION_KEY = os.environ.get("REGISTRATION_KEY", "")
