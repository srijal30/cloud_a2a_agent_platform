"""runs/{run_id} and runs/{run_id}/messages/{seq}. Written by the backend only."""

from db.client import get_client
from db.models import MessageDoc, RunDoc, utcnow

COLLECTION = "runs"


def new_run_id() -> str:
    return get_client().collection(COLLECTION).document().id


def create_run(run_id: str, run: RunDoc) -> None:
    get_client().collection(COLLECTION).document(run_id).set(run.model_dump())


def get_run(run_id: str) -> RunDoc | None:
    snap = get_client().collection(COLLECTION).document(run_id).get()
    return RunDoc(**snap.to_dict()) if snap.exists else None


def finish_run(run_id: str, status: str, output: str | None, error: str | None, step_count: int) -> None:
    """A plain field update (no read first), so no transaction is needed."""
    get_client().collection(COLLECTION).document(run_id).update({
        "status": status, "output": output, "error": error,
        "step_count": step_count, "finished_at": utcnow(),
    })


def add_message(run_id: str, msg: MessageDoc) -> None:
    (get_client().collection(COLLECTION).document(run_id)
     .collection("messages").document(f"{msg.seq:04d}").set(msg.model_dump()))
