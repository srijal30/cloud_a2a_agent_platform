"""Run one agent from the terminal, with tools from the MCP service (start it first).

    python -m mcp_server.server        # in another terminal
    python scripts/run_agent.py "search for X and save a note about it"
"""

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config  # noqa: E402
from backend.runtime.llm.base import Message  # noqa: E402
from backend.runtime.llm.gemini import GeminiLLM  # noqa: E402
from backend.runtime.loop import Agent, RunContext, run_agent  # noqa: E402
from backend.runtime.mcp_client import McpTools, RunIdentity  # noqa: E402


def print_message(msg: Message) -> None:
    if msg.role == "user":
        print(f"\n[user] {msg.text}")
    elif msg.role == "model":
        if msg.text:
            print(f"\n[model] {msg.text}")
        for c in msg.tool_calls:
            print(f"[model -> {c.name}] {json.dumps(c.args)}")
    else:
        r = msg.tool_result
        content = r.content if len(r.content) <= 300 else r.content[:300] + " ..."
        print(f"[{r.name} {'ERROR' if r.is_error else 'ok'}] {content}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--instructions", default="You are a helpful assistant. Use tools when they help.")
    parser.add_argument("--agent-id", default="cli")
    parser.add_argument("--owner-uid", default="cli")
    args = parser.parse_args()

    if not config.GEMINI_API_KEY:
        sys.exit("GEMINI_API_KEY is not set (put it in .env)")
    if not config.INTERNAL_TOKEN:
        sys.exit("INTERNAL_TOKEN is not set (put it in .env)")

    run_id = uuid.uuid4().hex
    ident = RunIdentity(agent_id=args.agent_id, run_id=run_id, root_run_id=run_id,
                        hop_count=0, owner_uid=args.owner_uid)
    llm = GeminiLLM(api_key=config.GEMINI_API_KEY, model=config.GEMINI_MODEL)
    ctx = RunContext(run_id=run_id, save_message=print_message)
    async with McpTools(config.MCP_URL, config.INTERNAL_TOKEN, ident) as tools:
        output = await run_agent(Agent(args.agent_id, args.instructions), args.task, llm, tools, ctx)
    print(f"\n=== output (run {run_id}) ===\n{output}")


if __name__ == "__main__":
    asyncio.run(main())
