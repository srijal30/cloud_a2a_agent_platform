"""MCP service configuration, read from environment variables (and a local .env file if present)."""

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

INTERNAL_TOKEN = os.environ.get("INTERNAL_TOKEN", "")
AGENTS_URL = os.environ.get("AGENTS_URL", "http://localhost:8000").rstrip("/")
HOST = os.environ.get("MCP_HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8001"))  # Cloud Run sets PORT
