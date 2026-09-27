import json

from app.schemas.ws import WsServerMessageType


def test_voice_transcript_creates_task(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    client.post(
        f"/api/v1/sessions/{session_id}/voice/recording",
        json={"recording": True},
    )
    result = client.post(
        f"/api/v1/sessions/{session_id}/voice/transcript",
        json={
            "transcript": "Teach me how to search Google",
            "is_final": True,
            "auto_start": True,
        },
    ).json()
    assert result["task_id"]
    assert result["task"]["scenario_id"] == "google_search"
    assert result["task"]["status"] == "waiting_for_user"


def test_voice_websocket_transcript(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    with client.websocket_connect(f"/ws/{session_id}") as ws:
        ws.receive_text()
        ws.send_text(
            json.dumps(
                {
                    "type": "voice_transcript",
                    "payload": {
                        "transcript": "Teach me how to search Google",
                        "is_final": True,
                        "auto_start": False,
                    },
                }
            )
        )
        saw = False
        for _ in range(5):
            msg = json.loads(ws.receive_text())
            if msg["type"] == WsServerMessageType.VOICE_TASK_CREATED.value:
                saw = True
                break
        assert saw
