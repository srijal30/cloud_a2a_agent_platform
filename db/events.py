"""events/{auto}: audit log and live activity. One document per event, never a growing array."""

from datetime import datetime

from db.client import get_client, newest_first, where
from db.models import EventDoc

COLLECTION = "events"


def add_event(event: EventDoc) -> None:
    get_client().collection(COLLECTION).add(event.model_dump())


def list_recent_events(owner_uid: str, limit: int, before: datetime | None = None) -> list[tuple[str, EventDoc]]:
    """Newest first, one page. Pass the last page's oldest ts as `before` for the next page."""
    query = where(get_client().collection(COLLECTION), "owner_uid", "==", owner_uid)
    return [(s.id, EventDoc(**s.to_dict())) for s in newest_first(query, "ts", limit, before).stream()]


def list_events_by_root(owner_uid: str, root_run_id: str, after: datetime | None = None) -> list[tuple[str, EventDoc]]:
    """One workflow's events as (event_id, event), oldest first, optionally only those after a time.

    Filters by equality only and does the time filter and sort here, so no composite index is needed.
    A chain has at most a few dozen events, so reading them all is cheap.
    """
    query = where(where(get_client().collection(COLLECTION), "owner_uid", "==", owner_uid),
                  "root_run_id", "==", root_run_id)
    found = [(snap.id, EventDoc(**snap.to_dict())) for snap in query.stream()]
    if after is not None:
        found = [(eid, e) for eid, e in found if e.ts > after]
    return sorted(found, key=lambda pair: pair[1].ts)
