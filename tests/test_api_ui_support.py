"""Routes added for the frontend: recent runs/events with paging, and static files.
Against the Firestore emulator."""

from datetime import timedelta

from db import events, runs
from db.models import EventDoc, RunDoc, utcnow


def me(api, h):
    return api.get("/api/me", headers=h).json()["uid"]


def make_runs(uid, agent_id, n):
    base = utcnow() - timedelta(hours=1)
    for i in range(n):
        run_id = runs.new_run_id()
        runs.create_run(run_id, RunDoc(owner_uid=uid, agent_id=agent_id, trigger="manual", root_run_id=run_id,
                                       input=f"task {i}", status="done", started_at=base + timedelta(minutes=i)))


def test_recent_runs_newest_first_with_paging_and_agent_filter(api, register):
    h = register()
    uid = me(api, h)
    make_runs(uid, "agent-a", 5)
    make_runs(uid, "agent-b", 2)

    first = api.get("/api/runs/recent?limit=3", headers=h).json()
    assert [r["input"] for r in first] == ["task 4", "task 3", "task 2"]  # agent-a's runs are the newest
    second = api.get("/api/runs/recent", params={"limit": 10, "before": first[-1]["started_at"]}, headers=h).json()
    assert [r["input"] for r in second] == ["task 1", "task 1", "task 0", "task 0"]

    only_b = api.get("/api/runs/recent?agent_id=agent-b", headers=h).json()
    assert {r["agent_id"] for r in only_b} == {"agent-b"} and len(only_b) == 2


def test_recent_events_paging_and_isolation(api, register):
    alice, bob = register("alice"), register("bob")
    uid = me(api, alice)
    base = utcnow() - timedelta(hours=1)
    for i in range(4):
        events.add_event(EventDoc(ts=base + timedelta(minutes=i), owner_uid=uid, agent_id="a", run_id="r",
                                  root_run_id="r", kind="mcp", action=f"tool_{i}", decision="allowed"))
    first = api.get("/api/events/recent?limit=2", headers=alice).json()
    assert [e["action"] for e in first] == ["tool_3", "tool_2"]
    rest = api.get("/api/events/recent", params={"limit": 10, "before": first[-1]["ts"]}, headers=alice).json()
    assert [e["action"] for e in rest] == ["tool_1", "tool_0"]
    assert api.get("/api/events/recent", headers=bob).json() == []


def test_frontend_is_served_and_api_still_wins(api):
    page = api.get("/")
    assert page.status_code == 200 and "<title>Agent Platform</title>" in page.text
    assert api.get("/app.js").status_code == 200
    assert api.get("/api/me").status_code == 401  # API routes aren't swallowed by the static mount
