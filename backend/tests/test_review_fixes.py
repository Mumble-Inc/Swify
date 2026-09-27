"""Regression tests for review fixes (routing, verify retry, generic goals)."""

from app.ai.router import bundle_for_goal
from app.ai.scenarios import is_google_search_demo
def test_bundle_routes_google_vs_generic():
    google = bundle_for_goal("Show me how to search Google")
    generic = bundle_for_goal("Build a desktop overlay prototype")
    assert is_google_search_demo("Show me how to search Google")
    assert type(google.screen).__name__ == "GoogleSearchScreenUnderstanding"
    assert type(generic.screen).__name__ == "GenericScreenUnderstanding"


def test_generic_goal_single_step_stub_flow(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Build a desktop overlay prototype"},
    ).json()["task_id"]
    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    assert started["status"] == "waiting_for_user"
    assert len(started["steps"]) == 1
    step_id = started["current_step_id"]
    client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={"event": {"type": "click", "step_id": step_id, "payload": {}}},
    )
    verify = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step_id, "context": {}}},
    ).json()
    assert verify["status"] == "passed"
    assert verify["details"].get("stub") is True


def test_failed_verification_returns_to_waiting_for_user(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Show me how to search Google"},
    ).json()["task_id"]
    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    step_id = started["current_step_id"]
    client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step_id, "context": {}}},
    )
    state = client.get(f"/api/v1/tasks/{task_id}").json()
    assert state["status"] == "waiting_for_user"
    step = next(s for s in state["steps"] if s["id"] == step_id)
    assert step["status"] == "active"
