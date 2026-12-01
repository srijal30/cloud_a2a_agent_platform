"""Create the composite indexes listed in firestore.indexes.json, using gcloud (no Firebase CLI needed).

    python scripts/create_indexes.py --project my-gcp-project

Safe to re-run: indexes that already exist are reported and skipped. Building takes a few minutes;
check with `gcloud firestore indexes composite list --project ...`.
"""

import argparse
import json
import subprocess
from pathlib import Path

INDEXES = Path(__file__).resolve().parent.parent / "firestore.indexes.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    project = parser.parse_args().project

    for index in json.loads(INDEXES.read_text())["indexes"]:
        cmd = ["gcloud", "firestore", "indexes", "composite", "create", f"--project={project}",
               f"--collection-group={index['collectionGroup']}", f"--query-scope={index['queryScope']}", "--async"]
        cmd += [f"--field-config=field-path={f['fieldPath']},order={f['order'].lower()}" for f in index["fields"]]
        label = f"{index['collectionGroup']}({', '.join(f['fieldPath'] + ' ' + f['order'].lower() for f in index['fields'])})"
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            print(f"creating {label}")
        elif "already exists" in result.stderr.lower():
            print(f"exists   {label}")
        else:
            raise SystemExit(f"failed   {label}\n{result.stderr}")


if __name__ == "__main__":
    main()
