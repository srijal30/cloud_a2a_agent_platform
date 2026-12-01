"""Create a user, two demo agents (researcher calls writer), a shared note, and least-privilege grants.

    python scripts/seed.py                       # user "demo"; password from DEMO_PASSWORD, else generated and printed
    python scripts/seed.py --username alice --password '...'

Agent ids are <username>-researcher and <username>-writer, so seeding several users never collides.
Safe to re-run: an existing user is reused (its password is left alone), its demo agents and grants are
overwritten, and an existing research-log note is kept.
"""

import argparse
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config  # noqa: E402,F401  (loads .env)
from backend.users.passwords import hash_password  # noqa: E402
from db import agents, notes, permissions, users  # noqa: E402
from db.models import AgentDoc, NoteDoc, PermissionsDoc, UserDoc  # noqa: E402

LOG_NOTE = "research-log"

WRITER_INSTRUCTIONS = """You are a writer. You receive research notes and sources from another agent.
Write a short, clear summary (about 150 words) of what the sources say, answering the question you were given.
Cite sources inline as [1], [2], ... and end with a numbered list of the source URLs. Cite only URLs you were
given, and cite every one that supports the summary. Use only the material you were given; do not browse.
Reply with the summary only."""

RESEARCHER_INSTRUCTIONS = f"""You are a researcher. You find and read sources; you do not write the final summary yourself.
Given a topic or question:
1. Use web_search to find relevant sources, and web_fetch to read the 2 or 3 most useful ones.
2. Use list_agents to find an agent that writes summaries, and give it your findings with call_agent.
   In the message, include the original question, and for each source its URL, title and the key facts you found.
3. Append one line to the note "{LOG_NOTE}" with notes_append: today's question and the URLs you used.
4. Reply with the writer's summary exactly as returned. If no suitable agent exists or the call fails,
   say so and give your own short summary."""


def grants(researcher_id: str, writer_id: str) -> dict[str, dict[str, bool]]:
    """Least privilege: the researcher gets what it needs; the writer uses no tools at all."""
    return {
        researcher_id: {
            "mcp:web_search": True, "mcp:web_fetch": True,
            "mcp:notes_list": True, "mcp:notes_read": True, "mcp:notes_write": True, "mcp:notes_append": True,
            f"note:{LOG_NOTE}:write": True,
            "mcp:list_agents": True, "mcp:call_agent": True, f"a2a:{writer_id}": True,
        },
        writer_id: {},
    }


def ensure_user(username: str, password: str | None) -> str:
    found = users.get_user_by_username(username)
    if found:
        print(f"user {username!r} exists (uid {found[0]}); password unchanged")
        return found[0]
    if not password:
        password = secrets.token_urlsafe(12)
        print(f"generated password for {username!r}: {password}")
    uid = users.create_user(UserDoc(username=username, password_hash=hash_password(password)))
    print(f"created user {username!r} (uid {uid})")
    return uid


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", default="demo")
    parser.add_argument("--password", default=os.environ.get("DEMO_PASSWORD"))
    args = parser.parse_args()

    username = args.username.lower()
    uid = ensure_user(username, args.password)
    researcher_id, writer_id = f"{username}-researcher", f"{username}-writer"

    agents.create_agent(AgentDoc(
        owner_uid=uid, name="Writer",
        description="Turns research notes and source URLs into a short summary that cites the sources.",
        instructions=WRITER_INSTRUCTIONS), agent_id=writer_id)
    agents.create_agent(AgentDoc(
        owner_uid=uid, name="Researcher",
        description="Researches a question on the web and returns a cited summary.",
        instructions=RESEARCHER_INSTRUCTIONS), agent_id=researcher_id)
    if notes.create_note(NoteDoc(owner_uid=uid, name=LOG_NOTE, text="")):
        print(f"created note {LOG_NOTE!r}")
    for agent_id, agent_grants in grants(researcher_id, writer_id).items():
        permissions.replace_permissions(agent_id, PermissionsDoc(owner_uid=uid, grants=agent_grants, updated_by=uid))
    print(f"seeded {researcher_id} and {writer_id} with grants")


if __name__ == "__main__":
    main()
