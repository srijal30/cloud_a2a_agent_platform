"""Print documents from a Firestore collection (the local emulator, per .env).

    python scripts/dump.py                 # list collections and document counts
    python scripts/dump.py events          # newest 20 documents
    python scripts/dump.py events -n 50
    python scripts/dump.py notes --full    # don't shorten long values
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config  # noqa: E402,F401  (loads .env)
from db.client import get_client  # noqa: E402


def shorten(value, full: bool):
    if isinstance(value, str) and not full and len(value) > 120:
        return value[:120] + "..."
    if isinstance(value, dict):
        return {k: shorten(v, full) for k, v in value.items()}
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("collection", nargs="?")
    parser.add_argument("-n", type=int, default=20)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    client = get_client()

    if not args.collection:
        for col in client.collections():
            print(f"{col.id}: {sum(1 for _ in col.stream())} docs")
        return

    docs = [(d.id, d.to_dict()) for d in client.collection(args.collection).stream()]
    time_field = next((f for f in ("ts", "updated_at", "started_at", "created_at")
                       if docs and f in docs[0][1]), None)
    if time_field:
        docs.sort(key=lambda d: d[1].get(time_field), reverse=True)
    for doc_id, data in docs[: args.n]:
        print(f"--- {doc_id}")
        print(json.dumps(shorten(data, args.full), indent=2, default=str))
    print(f"\n{min(len(docs), args.n)} of {len(docs)} docs in '{args.collection}'")


if __name__ == "__main__":
    main()
