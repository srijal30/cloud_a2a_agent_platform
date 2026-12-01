"""Notes tools. Notes belong to the user; an agent can only list, read or change the notes it is granted.

Each call needs the tool's key (mcp:notes_read, ...) and the note's key (note:<name>:read or :write);
see permission_keys(). The guard checks both before the tool runs.
"""

import asyncio

from db import notes
from mcp_server import permissions
from mcp_server.guard import current_identity

TOOL_NOTE_ACCESS = {"notes_read": "read", "notes_write": "write", "notes_append": "write"}


def permission_keys(tool: str):
    """Keys for one notes tool, as a function of the call's arguments (for server.register)."""
    access = TOOL_NOTE_ACCESS[tool]
    return lambda args: [f"mcp:{tool}", f"note:{args.get('name', '')}:{access}"]


def _agent() -> str:
    return f"agent:{current_identity().agent_id}"


async def notes_list() -> list[dict]:
    """List the notes you can use: their name, whether you can read or write them, and when they were last updated.
    Notes are shared with the user; follow your instructions about which notes to use and how."""
    ident = current_identity()
    found, grants = await asyncio.gather(asyncio.to_thread(notes.list_notes_by_owner, ident.owner_uid),
                                         asyncio.to_thread(permissions.load_grants, ident.agent_id))
    out = []
    for n in found:
        if permissions.decide(grants, f"note:{n.name}:write").allow:
            access = "write"
        elif permissions.decide(grants, f"note:{n.name}:read").allow:
            access = "read"
        else:
            continue
        out.append({"name": n.name, "access": access, "updated_at": n.updated_at.isoformat(), "chars": len(n.text)})
    return out


async def notes_read(name: str) -> dict:
    """Read a note by name. Returns {name, text}."""
    note = await asyncio.to_thread(notes.get_note, current_identity().owner_uid, name)
    if note is None:
        raise ValueError(f"no note named {name!r}")
    return {"name": note.name, "text": note.text}


async def notes_write(name: str, text: str) -> dict:
    """Replace a note's whole text. To add to it instead, use notes_append."""
    if not await asyncio.to_thread(notes.set_text, current_identity().owner_uid, name, text, _agent()):
        raise ValueError(f"no note named {name!r}")
    return {"name": name, "chars": len(text)}


async def notes_append(name: str, text: str) -> dict:
    """Add text to the end of a note, on a new line. Good for logs and running lists."""
    if not await asyncio.to_thread(notes.append_text, current_identity().owner_uid, name, text, _agent()):
        raise ValueError(f"no note named {name!r}")
    return {"name": name}
