"""MCP client auth: on Cloud Run it adds a Google ID token for the MCP service's base URL. No network."""

import asyncio

import google.oauth2.id_token

from backend.runtime import mcp_client
from backend.runtime.mcp_client import McpTools, RunIdentity

IDENT = RunIdentity(agent_id="a", run_id="r", root_run_id="r", hop_count=0, owner_uid="u")


def test_id_token_audience_is_the_service_base_url(monkeypatch):
    seen = []
    monkeypatch.setattr(google.oauth2.id_token, "fetch_id_token", lambda request, audience: seen.append(audience) or "tok")
    assert mcp_client._google_id_token("https://mcp-abc-uc.a.run.app/mcp") == "tok"
    assert seen == ["https://mcp-abc-uc.a.run.app"]


def test_google_auth_adds_bearer_header_and_local_mode_does_not(monkeypatch):
    monkeypatch.setattr(mcp_client, "_google_id_token", lambda url: "tok")

    class Stop(Exception):
        pass

    def stop(*args, **kwargs):  # stop before any network connection is made
        raise Stop

    monkeypatch.setattr(mcp_client.httpx2, "AsyncClient", stop)
    for google_auth, expected in [(True, "Bearer tok"), (False, None)]:
        tools = McpTools("https://mcp.example/mcp", "internal", IDENT, google_auth=google_auth)
        try:
            asyncio.run(tools.__aenter__())
        except Stop:
            pass
        assert tools._headers.get("Authorization") == expected
        assert tools._headers["X-Internal-Token"] == "internal"
