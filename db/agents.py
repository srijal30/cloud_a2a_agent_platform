"""agents/{agent_id}. Written by the backend only."""

from db.client import get_client
from db.models import AgentDoc

COLLECTION = "agents"


def get_agent(agent_id: str) -> AgentDoc | None:
    snap = get_client().collection(COLLECTION).document(agent_id).get()
    return AgentDoc(**snap.to_dict()) if snap.exists else None


def list_agents_by_owner(owner_uid: str) -> list[tuple[str, AgentDoc]]:
    """All of one owner's agents as (agent_id, agent). Read by the MCP service for list_agents."""
    query = get_client().collection(COLLECTION).where("owner_uid", "==", owner_uid)
    return [(snap.id, AgentDoc(**snap.to_dict())) for snap in query.stream()]


def create_agent(agent: AgentDoc, agent_id: str | None = None) -> str:
    """Creates (or, with an explicit id, overwrites) an agent. Returns its id."""
    ref = get_client().collection(COLLECTION).document(agent_id)  # None = auto id
    ref.set(agent.model_dump())
    return ref.id
