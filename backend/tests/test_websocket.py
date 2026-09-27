import json

import pytest
from starlette.websockets import WebSocketDisconnect

from app.schemas.ws import WsServerMessageType


def _session_and_task(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "search google"},
    ).json()["task_id"]
    return session_id, task_id


def test_websocket_session_started(client):
    session_id, _ = _session_and_task(client)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        msg = json.loads(ws.receive_text())
        assert msg["type"] == WsServerMessageType.SESSION_STARTED.value
        assert msg["session_id"] == session_id


def test_websocket_invalid_session(client):
    try:
        with client.websocket_connect("/ws/invalid-session") as ws:
            ws.receive_text()
    except WebSocketDisconnect:
        pass
    else:
        pytest.fail("Expected WebSocketDisconnect for invalid session")


def test_websocket_user_action_and_verification(client):
    session_id, task_id = _session_and_task(client)
    client.post(f"/api/v1/tasks/{task_id}/start")
    state = client.get(f"/api/v1/tasks/{task_id}").json()
    step_id = state["current_step_id"]

    with client.websocket_connect(f"/ws/{session_id}") as ws:
        ws.receive_text()
        ws.send_text(
            json.dumps(
                {
                    "type": "user_action",
                    "task_id": task_id,
                    "payload": {"step_id": step_id, "action_type": "click"},
                }
            )
        )
        ws.send_text(
            json.dumps(
                {
                    "type": "verification_request",
                    "task_id": task_id,
                    "payload": {"step_id": step_id, "context": {}},
                }
            )
        )
        types = []
        for _ in range(6):
            data = json.loads(ws.receive_text())
            types.append(data["type"])
            if data["type"] == WsServerMessageType.VERIFICATION_RESULT.value:
                break
        assert WsServerMessageType.VERIFICATION_RESULT.value in types


def test_websocket_message_structure(client):
    session_id, _ = _session_and_task(client)
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        msg = json.loads(ws.receive_text())
        assert "type" in msg
        assert "payload" in msg
        assert "timestamp" in msg
