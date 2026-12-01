"""events/{auto}: audit log and live activity. One document per event, never a growing array."""

from db.client import get_client
from db.models import EventDoc

COLLECTION = "events"


def add_event(event: EventDoc) -> None:
    get_client().collection(COLLECTION).add(event.model_dump())
