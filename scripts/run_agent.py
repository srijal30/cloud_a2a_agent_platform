"""Run one agent (from Firestore) from the terminal, through the same start_run() as A2A.

Needs the emulator, the MCP service, and (for handoffs) the backend running:

    python scripts/seed.py
    python scripts/run_agent.py demo-researcher "What is the A2A protocol?"
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config  # noqa: E402
from backend.runtime.llm.base import Message  # noqa: E402
from backend.runtime.service import RunRequest, start_run  # noqa: E402
from db.users import get_user_by_username  # noqa: E402


def print_message(msg: Message) -> None:
    if msg.role == "user":
        print(f"\n[user] {msg.text}")
    elif msg.role == "model":
        if msg.text:
            print(f"\n[model] {msg.text}")
        for c in msg.tool_calls:
            args = json.dumps(c.args)
            print(f"[model -> {c.name}] {args if len(args) <= 300 else args[:300] + ' ...'}")
    else:
        r = msg.tool_result
        content = r.content if len(r.content) <= 300 else r.content[:300] + " ..."
        print(f"[{r.name} {'ERROR' if r.is_error else 'ok'}] {content}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("agent_id")
    parser.add_argument("task")
    parser.add_argument("--user", default="demo", help="username of the agent's owner")
    args = parser.parse_args()

    if not config.INTERNAL_TOKEN or (config.GEMINI_BACKEND != "vertex" and not config.GEMINI_API_KEY):
        sys.exit("INTERNAL_TOKEN and GEMINI_API_KEY (or GEMINI_BACKEND=vertex) must be set (put them in .env)")
    found = get_user_by_username(args.user.lower())
    if not found:
        sys.exit(f"no user {args.user!r} (run scripts/seed.py)")

    outcome = await start_run(RunRequest(agent_id=args.agent_id, input=args.task, trigger="manual",
                                         owner_uid=found[0]), on_message=print_message)
    print(f"\n=== run {outcome.run_id}: {outcome.status} ===")
    print(outcome.output if outcome.status == "done" else outcome.error)


if __name__ == "__main__":
    asyncio.run(main())
