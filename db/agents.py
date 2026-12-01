"""agents/{agent_id}. Written by the backend only (the MCP service reads it for list_agents)."""

from db.client import get_client, where
from db.models import AgentDoc, utcnow

COLLECTION = "agents"


def get_agent(agent_id: str) -> AgentDoc | None:
    snap = get_client().collection(COLLECTION).document(agent_id).get()
    return AgentDoc(**snap.to_dict()) if snap.exists else None


def list_agents_by_owner(owner_uid: str) -> list[tuple[str, AgentDoc]]:
    """All of one owner's agents as (agent_id, agent), oldest first."""
    query = where(get_client().collection(COLLECTION), "owner_uid", "==", owner_uid)
    found = [(snap.id, AgentDoc(**snap.to_dict())) for snap in query.stream()]
    return sorted(found, key=lambda pair: pair[1].created_at)


def create_agent(agent: AgentDoc, agent_id: str | None = None) -> str:
    """Creates (or, with an explicit id, overwrites) an agent. Returns its id."""
    ref = get_client().collection(COLLECTION).document(agent_id)  # None = auto id
    ref.set(agent.model_dump())
    return ref.id


def update_agent(agent_id: str, fields: dict) -> None:
    get_client().collection(COLLECTION).document(agent_id).update({**fields, "updated_at": utcnow()})


def delete_agent(agent_id: str) -> None:
    get_client().collection(COLLECTION).document(agent_id).delete()
