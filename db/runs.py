"""runs/{run_id} and runs/{run_id}/messages/{seq}. Written by the backend only."""

from datetime import datetime

from db.client import get_client, newest_first, where
from db.models import MessageDoc, RunDoc, utcnow

COLLECTION = "runs"


def new_run_id() -> str:
    return get_client().collection(COLLECTION).document().id


def create_run(run_id: str, run: RunDoc) -> None:
    get_client().collection(COLLECTION).document(run_id).set(run.model_dump())


def get_run(run_id: str) -> RunDoc | None:
    snap = get_client().collection(COLLECTION).document(run_id).get()
    return RunDoc(**snap.to_dict()) if snap.exists else None


def list_runs_by_root(owner_uid: str, root_run_id: str) -> list[tuple[str, RunDoc]]:
    """One workflow's runs as (run_id, run), oldest first. Equality filters only, so no composite index."""
    query = where(where(get_client().collection(COLLECTION), "owner_uid", "==", owner_uid),
                  "root_run_id", "==", root_run_id)
    found = [(snap.id, RunDoc(**snap.to_dict())) for snap in query.stream()]
    return sorted(found, key=lambda pair: pair[1].started_at)


def list_recent_runs(owner_uid: str, limit: int, before: datetime | None = None,
                     agent_id: str | None = None) -> list[tuple[str, RunDoc]]:
    """Newest first, one page. Pass the last page's oldest started_at as `before` for the next page."""
    query = where(get_client().collection(COLLECTION), "owner_uid", "==", owner_uid)
    if agent_id:
        query = where(query, "agent_id", "==", agent_id)
    return [(s.id, RunDoc(**s.to_dict())) for s in newest_first(query, "started_at", limit, before).stream()]


def finish_run(run_id: str, status: str, output: str | None, error: str | None, step_count: int) -> None:
    """A plain field update (no read first), so no transaction is needed."""
    get_client().collection(COLLECTION).document(run_id).update({
        "status": status, "output": output, "error": error,
        "step_count": step_count, "finished_at": utcnow(),
    })


def add_message(run_id: str, msg: MessageDoc) -> None:
    (get_client().collection(COLLECTION).document(run_id)
     .collection("messages").document(f"{msg.seq:04d}").set(msg.model_dump()))


def list_messages(run_id: str) -> list[MessageDoc]:
    """In seq order (document ids are zero-padded seq numbers)."""
    snaps = get_client().collection(COLLECTION).document(run_id).collection("messages").stream()
    return sorted((MessageDoc(**s.to_dict()) for s in snaps), key=lambda m: m.seq)
