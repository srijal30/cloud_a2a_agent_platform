"""MCP service: registers tools behind the guard and serves them over stateless streamable HTTP.

The only mcp_server file that imports the mcp library.

    python -m mcp_server.server
"""

import hmac
import inspect
import json
import logging
from typing import Any, Awaitable, Callable

import uvicorn
from mcp.server.mcpserver import Context, MCPServer
from mcp_types import CallToolResult, TextContent

from mcp_server import config
from mcp_server.guard import run_guarded
from mcp_server.tools import a2a, notes, web

mcp = MCPServer("agent-platform-tools")


def register(fn: Callable[..., Awaitable[Any]], keys_fn: Callable[[dict], list[str]] | None = None,
             kind: str = "mcp") -> None:
    """Expose fn as an MCP tool whose every call goes through run_guarded.

    The handler takes fn's own parameters (so the input schema is generated from fn)
    plus the MCP Context, which carries the request headers. The permission keys are
    [mcp:<tool name>], or keys_fn(arguments) for tools that also need a per-resource key
    (a note, another agent). Every key must be granted.
    """
    name = fn.__name__

    async def handler(ctx: Context, **kwargs: Any) -> CallToolResult:
        keys = keys_fn(kwargs) if keys_fn else [f"mcp:{name}"]
        outcome = await run_guarded(name, keys, fn, kwargs, ctx.headers or {}, kind=kind)
        return CallToolResult(content=[TextContent(type="text", text=outcome.text)], is_error=outcome.is_error)

    sig = inspect.signature(fn)
    ctx_param = inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, annotation=Context)
    handler.__signature__ = sig.replace(parameters=[*sig.parameters.values(), ctx_param],
                                        return_annotation=CallToolResult)
    handler.__annotations__ = {**fn.__annotations__, "ctx": Context, "return": CallToolResult}
    handler.__name__ = name
    mcp.add_tool(handler, name=name, description=inspect.getdoc(fn))


register(web.web_search)
register(web.web_fetch)
register(notes.notes_list)
register(notes.notes_read, keys_fn=notes.permission_keys("notes_read"))
register(notes.notes_write, keys_fn=notes.permission_keys("notes_write"))
register(notes.notes_append, keys_fn=notes.permission_keys("notes_append"))
register(a2a.list_agents)
register(a2a.call_agent, keys_fn=a2a.permission_keys, kind="a2a")


class InternalTokenMiddleware:
    """Rejects every HTTP request without the right X-Internal-Token, before MCP sees it."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            got = dict(scope["headers"]).get(b"x-internal-token", b"")
            if not hmac.compare_digest(got, self.token):
                body = json.dumps({"error": {"code": "unauthorized", "message": "bad internal token"}}).encode()
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


def create_app():
    if not config.INTERNAL_TOKEN:
        raise SystemExit("INTERNAL_TOKEN is not set")
    app = mcp.streamable_http_app(stateless_http=True, streamable_http_path="/mcp", host=config.HOST)
    return InternalTokenMiddleware(app, config.INTERNAL_TOKEN)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(create_app(), host=config.HOST, port=config.PORT)
