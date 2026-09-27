"""End-to-end REST flow for the Google search tutoring demo."""

import json

from app.schemas.common import TaskStatus
from app.schemas.ws import WsServerMessageType

GOAL = "Show me how to search Google"


def _session_id(client) -> str:
    return client.post("/api/v1/sessions", json={"metadata": {"demo": "google"}}).json()["id"]


def test_google_search_full_rest_flow_to_completion(client):
    session_id = _session_id(client)
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": GOAL},
    ).json()["task_id"]

    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    assert started["status"] == TaskStatus.WAITING_FOR_USER.value
    assert len(started["steps"]) == 2
    assert started["steps"][0]["id"] == "step-1"
    guide1 = started["steps"][0]["guidance"]
    assert guide1["instruction"] == "Click the Google search box"
    assert guide1["target"]["x"] == 420

    step1 = started["current_step_id"]
    assert step1 == "step-1"

    client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={"event": {"type": "click", "step_id": step1, "payload": {"x": 450, "y": 320}}},
    )
    v1 = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step1, "context": {}}},
    ).json()
    assert v1["status"] == "passed"

    after_step1 = client.post(f"/api/v1/tasks/{task_id}/advance").json()
    assert after_step1["current_step_id"] == "step-2"
    assert after_step1["steps"][1]["guidance"]["instruction"].startswith(
        "Press Enter or click Google Search"
    )

    step2 = "step-2"
    client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={
            "event": {
                "type": "key",
                "step_id": step2,
                "payload": {"key": "Enter"},
            }
        },
    )
    v2 = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step2, "context": {}}},
    ).json()
    assert v2["status"] == "passed"

    final = client.post(f"/api/v1/tasks/{task_id}/advance").json()
    assert final["status"] == TaskStatus.COMPLETED.value
    assert final["current_step_id"] is None


def test_google_search_verify_step2_fails_on_click_only(client):
    session_id = _session_id(client)
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": GOAL},
    ).json()["task_id"]
    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    step1 = started["current_step_id"]
    client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={"event": {"type": "click", "step_id": step1, "payload": {}}},
    )
    client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step1, "context": {}}},
    )
    client.post(f"/api/v1/tasks/{task_id}/advance")
    client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={"event": {"type": "click", "step_id": "step-2", "payload": {}}},
    )
    result = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": "step-2", "context": {}}},
    ).json()
    assert result["status"] == "failed"


def test_google_search_verify_step1_fails_without_user_action(client):
    session_id = _session_id(client)
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": GOAL},
    ).json()["task_id"]
    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    step1 = started["current_step_id"]

    result = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step1, "context": {}}},
    ).json()
    assert result["status"] == "failed"


def test_google_search_websocket_flow_collects_lifecycle_events(client):
    session_id = _session_id(client)
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": GOAL},
    ).json()["task_id"]

    with client.websocket_connect(f"/ws/{session_id}") as ws:
        ws.receive_text()
        client.post(f"/api/v1/tasks/{task_id}/start")
        types = []
        for _ in range(8):
            msg = json.loads(ws.receive_text())
            types.append(msg["type"])
            if msg["type"] == WsServerMessageType.WAITING_FOR_USER.value and len(types) >= 3:
                break

        assert WsServerMessageType.TASK_STARTED.value in types
        assert WsServerMessageType.GUIDE.value in types
        assert WsServerMessageType.WAITING_FOR_USER.value in types

        step1 = client.get(f"/api/v1/tasks/{task_id}").json()["current_step_id"]
        ws.send_text(
            json.dumps(
                {
                    "type": "user_action",
                    "task_id": task_id,
                    "payload": {"step_id": step1, "action_type": "click"},
                }
            )
        )
        ws.send_text(
            json.dumps(
                {
                    "type": "verification_request",
                    "task_id": task_id,
                    "payload": {"step_id": step1, "context": {}},
                }
            )
        )
        for _ in range(6):
            msg = json.loads(ws.receive_text())
            types.append(msg["type"])
            if msg["type"] == WsServerMessageType.STEP_COMPLETED.value:
                break

        assert WsServerMessageType.VERIFICATION_RESULT.value in types
        assert WsServerMessageType.STEP_COMPLETED.value in types
