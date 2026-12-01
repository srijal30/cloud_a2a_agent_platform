"""Create the demo agents (researcher hands off to writer). Safe to re-run: fixed ids are overwritten.

    python scripts/seed.py [--owner-uid demo]

Step 5 extends this with a demo user and grants.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config  # noqa: E402,F401  (loads .env)
from db.agents import create_agent  # noqa: E402
from db.models import AgentDoc, Skill  # noqa: E402

WRITER_ID = "demo-writer"
RESEARCHER_ID = "demo-researcher"

WRITER_INSTRUCTIONS = """You are a writer. You receive research notes and sources from another agent.
Write a short, clear summary (about 150 words) of what the sources say, answering the question you were given.
Cite sources inline as [1], [2], ... and end with a numbered list of the source URLs.
Use only the material you were given; do not browse. Reply with the summary only."""

RESEARCHER_INSTRUCTIONS = """You are a researcher. You find and read sources; you do not write the final summary yourself.
Given a topic or question:
1. Use web_search to find relevant sources, and web_fetch to read the 2 or 3 most useful ones.
2. Use list_agents to find an agent with a skill for writing summaries, and hand your findings to it
   with send_to_agent. In the message, include the original question, and for each source its URL,
   title and the key facts you found.
3. Reply with that agent's summary exactly as returned. If no suitable agent exists or the handoff fails,
   say so and give your own short summary."""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner-uid", default="demo")
    owner = parser.parse_args().owner_uid

    create_agent(AgentDoc(
        owner_uid=owner, name="Writer", description="Turns sources into a short cited summary.",
        instructions=WRITER_INSTRUCTIONS,
        skills=[Skill(id="write_summary", name="Write summary",
                      description="Write a short cited summary from research notes and sources.",
                      tags=["writing", "summary"])],
    ), agent_id=WRITER_ID)
    create_agent(AgentDoc(
        owner_uid=owner, name="Researcher", description="Finds sources on the web and gets them summarized.",
        instructions=RESEARCHER_INSTRUCTIONS,
        skills=[Skill(id="research", name="Research", description="Research a topic on the web.",
                      tags=["research", "web"])],
    ), agent_id=RESEARCHER_ID)
    print(f"seeded {RESEARCHER_ID} and {WRITER_ID} for owner {owner!r}")


if __name__ == "__main__":
    main()
