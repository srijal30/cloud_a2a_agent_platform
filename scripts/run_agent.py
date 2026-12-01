"""Run one agent from the terminal.

    python scripts/run_agent.py "what's 17*23 plus the current hour?"
"""

import argparse
import asyncio
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config  # noqa: E402
from backend.runtime.llm.base import Message, ToolSpec  # noqa: E402
from backend.runtime.llm.gemini import GeminiLLM  # noqa: E402
from backend.runtime.loop import Agent, CallResult, RunContext, run_agent  # noqa: E402


class FakeTools:
    """In-process stand-in for the MCP service until step 2."""

    async def list_tools(self) -> list[ToolSpec]:
        return [
            ToolSpec("get_time", "Current local date and time.", {"type": "object", "properties": {}}),
            ToolSpec("add_numbers", "Add a list of numbers.", {
                "type": "object",
                "properties": {"numbers": {"type": "array", "items": {"type": "number"}}},
                "required": ["numbers"],
            }),
            ToolSpec("multiply_numbers", "Multiply a list of numbers.", {
                "type": "object",
                "properties": {"numbers": {"type": "array", "items": {"type": "number"}}},
                "required": ["numbers"],
            }),
        ]

    async def call(self, name: str, args: dict) -> CallResult:
        if name == "get_time":
            return CallResult(datetime.now().isoformat(timespec="seconds"))
        if name == "add_numbers":
            return CallResult(str(sum(args["numbers"])))
        if name == "multiply_numbers":
            product = 1
            for n in args["numbers"]:
                product *= n
            return CallResult(str(product))
        return CallResult(f"unknown tool: {name}", is_error=True)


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
        print(f"[{r.name} {'ERROR' if r.is_error else 'ok'}] {r.content}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--instructions", default="You are a helpful assistant. Use tools when they help.")
    args = parser.parse_args()

    if not config.GEMINI_API_KEY:
        sys.exit("GEMINI_API_KEY is not set (put it in .env)")

    llm = GeminiLLM(api_key=config.GEMINI_API_KEY, model=config.GEMINI_MODEL)
    ctx = RunContext(run_id=uuid.uuid4().hex, save_message=print_message)
    output = await run_agent(Agent("cli", args.instructions), args.task, llm, FakeTools(), ctx)
    print(f"\n=== output ===\n{output}")


if __name__ == "__main__":
    asyncio.run(main())
