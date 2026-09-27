"""Scenario-independent tutoring engine tests."""

from app.ai.router import bundle_for_goal
from app.ai.scenarios.registry import resolve_scenario
from app.schemas.common import TaskStatus


def test_google_goal_resolves_google_search_scenario():
    scenario = resolve_scenario("Teach me how to search Google")
    assert scenario.id == "google_search"
    bundle = bundle_for_goal("Teach me how to search Google")
    assert bundle.scenario_id == "google_search"
    assert hasattr(bundle, "grounding")


def test_irctc_goal_resolves_irctc_scenario():
    scenario = resolve_scenario("Teach me how to book a train on IRCTC")
    assert scenario.id == "irctc_train_booking"


def test_generic_goal_has_no_hardcoded_google_bounds(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Teach me how to use Figma"},
    ).json()["task_id"]
    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    assert started["scenario_id"] == "generic"
    guide = started["steps"][0]["guidance"]
    assert guide["target"] is None
    assert guide["coordinate_space"] == "virtual_screen_primary"


def test_screen_observation_persisted(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Show me how to search Google"},
    ).json()["task_id"]
    updated = client.post(
        f"/api/v1/tasks/{task_id}/screen",
        json={
            "screen": {
                "frame_ref": "frame-abc",
                "display_width": 1920,
                "display_height": 1080,
                "scale_factor": 1.0,
            }
        },
    ).json()
    assert updated["screen"]["frame_ref"] == "frame-abc"


def test_failed_verification_reguides_without_advance(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Show me how to search Google"},
    ).json()["task_id"]
    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    step1 = started["current_step_id"]
    failed = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step1, "context": {}}},
    ).json()
    assert failed["status"] == "failed"
    assert failed.get("expected_action")
    state = client.get(f"/api/v1/tasks/{task_id}").json()
    assert state["status"] == TaskStatus.WAITING_FOR_USER.value
    assert state["steps"][0]["guidance"] is not None
    advance = client.post(f"/api/v1/tasks/{task_id}/advance")
    assert advance.status_code == 400


def test_verification_result_includes_observed_action(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Show me how to search Google"},
    ).json()["task_id"]
    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    step1 = started["current_step_id"]
    client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={"event": {"type": "click", "step_id": step1, "payload": {}}},
    )
    passed = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step1, "context": {}}},
    ).json()
    assert passed["status"] == "passed"
    assert passed.get("observed_action")
