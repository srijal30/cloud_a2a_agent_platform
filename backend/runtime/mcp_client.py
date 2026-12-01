"""MCP client for the agent loop. The only backend file that imports mcp (and its httpx2), and google-auth.

One connection per run: open with `async with McpTools(...) as tools`, then pass `tools` to run_agent.

With google_auth=True (MCP_AUTH=google, on Cloud Run) every request also carries a Google ID token for the
MCP service's URL, so Cloud Run lets only the backend's service account through before our code even runs.
"""

import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from backend.runtime.llm.base import ToolSpec
from backend.runtime.loop import CallResult

# A tool call can be a whole A2A sub-run (step 3), so reads get a long timeout.
TIMEOUT = httpx2.Timeout(600.0, connect=10.0)


@dataclass
class RunIdentity:
    agent_id: str
    run_id: str
    root_run_id: str
    hop_count: int
    owner_uid: str


def _google_id_token(url: str) -> str:
    """ID token whose audience is the service's base URL (what Cloud Run checks). Blocking."""
    import google.auth.transport.requests
    import google.oauth2.id_token

    parsed = urlparse(url)
    audience = f"{parsed.scheme}://{parsed.netloc}"
    return google.oauth2.id_token.fetch_id_token(google.auth.transport.requests.Request(), audience)


class McpTools:
    def __init__(self, url: str, internal_token: str, ident: RunIdentity, google_auth: bool = False):
        self._url = url
        self._google_auth = google_auth
        self._headers = {
            "X-Internal-Token": internal_token,
            "X-Agent-Id": ident.agent_id,
            "X-Run-Id": ident.run_id,
            "X-Root-Run-Id": ident.root_run_id,
            "X-Hop-Count": str(ident.hop_count),
            "X-Owner-Uid": ident.owner_uid,
        }
        self._stack = AsyncExitStack()
        self._client: Client | None = None

    async def __aenter__(self) -> "McpTools":
        if self._google_auth:  # one token per run; they last an hour, runs at most ten minutes
            self._headers["Authorization"] = f"Bearer {await asyncio.to_thread(_google_id_token, self._url)}"
        http = await self._stack.enter_async_context(httpx2.AsyncClient(headers=self._headers, timeout=TIMEOUT))
        self._client = await self._stack.enter_async_context(
            Client(streamable_http_client(self._url, http_client=http)))
        return self

    async def __aexit__(self, *exc) -> None:
        await self._stack.aclose()

    async def list_tools(self) -> list[ToolSpec]:
        result = await self._client.list_tools()
        return [ToolSpec(name=t.name, description=t.description or "", input_schema=t.input_schema)
                for t in result.tools]

    async def call(self, name: str, args: dict) -> CallResult:
        result = await self._client.call_tool(name, args)
        text = "\n".join(block.text for block in result.content if getattr(block, "text", None))
        return CallResult(content=text, is_error=bool(result.is_error))
