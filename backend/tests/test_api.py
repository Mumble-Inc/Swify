"""REST and WebSocket surface: validation, session lifecycle, event stream."""

from __future__ import annotations

from tests.conftest import DISPLAY, SAFARI_ADDRESS_BAR, element, focus_on, safari_snapshot

GOAL = "use google to find information"
IRCTC_GOAL = "Book a train from Chennai to Bangalore on IRCTC"
REJECT_SAFARI = "which isn't where I'd do that"


def observation_payload(**overrides) -> dict:
    payload = {
        "observation_id": "obs-1",
        "ax": safari_snapshot().model_dump(mode="json"),
        "display": DISPLAY.model_dump(mode="json"),
    }
    payload.update(overrides)
    return payload


class TestHealth:
    def test_reports_service_and_provider_state(self, client):
        body = client.get("/health").json()
        assert body["status"] == "ok"
        assert body["service"] == "swify-backend"
        assert body["model_provider"] is False


class TestSessions:
    def test_creates_a_session(self, client):
        response = client.post("/api/v1/sessions")
        assert response.status_code == 201
        assert response.json()["id"].startswith("ses_")


class TestStartLesson:
    def test_starts_and_returns_state(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        response = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": GOAL,
                "observation": observation_payload(),
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["phase"] == "waiting_for_user"
        assert body["current_step_id"] == "reach-search-engine-focus-address"
        assert len(body["steps"]) == 4

    def test_unknown_session_is_404(self, client):
        response = client.post(
            "/api/v1/lessons",
            json={
                "session_id": "ses_nope",
                "goal": GOAL,
                "observation": observation_payload(),
            },
        )
        assert response.status_code == 404

    def test_irctc_on_safari_never_returns_safari_rejection(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        extra = [
            element("AXTextField", "From", 200, 300, 180, 28, depth=8, in_web_area=True),
            element("AXTextField", "To", 400, 300, 180, 28, depth=8, in_web_area=True),
        ]
        obs = safari_snapshot(
            url="https://www.irctc.co.in/",
            window_title="IRCTC",
            extra=extra,
        )
        response = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": IRCTC_GOAL,
                "observation": observation_payload(ax=obs.model_dump(mode="json")),
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["phase"] != "failed"
        failure = body.get("failure") or ""
        assert REJECT_SAFARI not in failure
        assert body["current_step_id"] in {
            "focus-origin",
            "enter-origin",
            "reach-booking-site-focus-address",
        }

    def test_blank_goal_is_rejected(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        response = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": "   ",
                "observation": observation_payload(),
            },
        )
        assert response.status_code == 422

    def test_oversized_goal_is_rejected(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        response = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": "x" * 5000,
                "observation": observation_payload(),
            },
        )
        assert response.status_code == 422

    def test_unknown_lesson_is_404(self, client):
        assert client.get("/api/v1/lessons/task_nope").status_code == 404


class TestNoProgressionEndpoints:
    """Progression is server-owned; there must be no way to force it over REST."""

    def test_verify_and_advance_endpoints_do_not_exist(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        task = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": GOAL,
                "observation": observation_payload(),
            },
        ).json()["task_id"]
        for path in (f"/api/v1/lessons/{task}/advance", f"/api/v1/lessons/{task}/verify"):
            assert client.post(path).status_code in (404, 405)


class TestDiagnosticsGating:
    def test_hidden_unless_debug(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        task = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": GOAL,
                "observation": observation_payload(),
            },
        ).json()["task_id"]
        assert client.get(f"/api/v1/lessons/{task}/diagnostics").status_code == 404

    def test_available_in_debug(self, client, monkeypatch):
        from app.config import get_settings

        get_settings.cache_clear()
        monkeypatch.setenv("SWIFY_DEBUG", "true")
        try:
            session = client.post("/api/v1/sessions").json()["id"]
            task = client.post(
                "/api/v1/lessons",
                json={
                    "session_id": session,
                    "goal": GOAL,
                    "observation": observation_payload(),
                },
            ).json()["task_id"]
            body = client.get(f"/api/v1/lessons/{task}/diagnostics").json()
            assert body["steps"][0]["verify_kind"] == "target_focused"
            assert body["steps"][0]["grounding"]["found"] is True
        finally:
            # The cached Settings must not leak the debug flag into later tests.
            get_settings.cache_clear()


class TestWebSocket:
    def test_rejects_an_unknown_session(self, client):
        from starlette.websockets import WebSocketDisconnect
        import pytest

        with pytest.raises(WebSocketDisconnect) as exc:
            with client.websocket_connect("/ws/ses_nope"):
                pass
        assert exc.value.code == 4404

    def test_greets_a_known_session(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        with client.websocket_connect(f"/ws/{session}") as ws:
            assert ws.receive_json()["type"] == "session_started"

    def test_observation_drives_progression(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        with client.websocket_connect(f"/ws/{session}") as ws:
            ws.receive_json()  # session_started
            task = client.post(
                "/api/v1/lessons",
                json={
                    "session_id": session,
                    "goal": GOAL,
                    "observation": observation_payload(),
                },
            ).json()["task_id"]

            # task_state + guide from lesson start.
            events = [ws.receive_json() for _ in range(2)]
            assert [e["type"] for e in events] == ["task_state", "guide"]

            ws.send_json(
                {
                    "type": "observation",
                    "task_id": task,
                    "payload": observation_payload(
                        observation_id="obs-2",
                        for_step_id="reach-search-engine-focus-address",
                        focus=focus_on(SAFARI_ADDRESS_BAR).model_dump(mode="json"),
                    ),
                }
            )
            types = [ws.receive_json()["type"] for _ in range(3)]
            assert types == ["verification", "step_completed", "guide"]

    def test_malformed_messages_are_reported_not_fatal(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        with client.websocket_connect(f"/ws/{session}") as ws:
            ws.receive_json()
            ws.send_text("not json")
            assert ws.receive_json()["payload"]["message"] == "invalid JSON"

            ws.send_json({"type": "observation"})
            assert ws.receive_json()["payload"]["message"] == "task_id required"

            ws.send_json({"type": "observation", "task_id": "t", "payload": {}})
            assert ws.receive_json()["payload"]["message"] == "invalid observation"

            ws.send_json({"type": "nonsense", "task_id": "t"})
            assert ws.receive_json()["payload"]["message"] == "unknown message type"

            # Still alive.
            ws.send_json({"type": "cancel", "task_id": "t"})

    def test_oversized_message_is_rejected(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        with client.websocket_connect(f"/ws/{session}") as ws:
            ws.receive_json()
            ws.send_text("x" * (512 * 1024 + 10))
            assert ws.receive_json()["payload"]["message"] == "message too large"

    def test_cancel_marks_the_lesson_failed(self, client):
        session = client.post("/api/v1/sessions").json()["id"]
        with client.websocket_connect(f"/ws/{session}") as ws:
            ws.receive_json()
            task = client.post(
                "/api/v1/lessons",
                json={
                    "session_id": session,
                    "goal": GOAL,
                    "observation": observation_payload(),
                },
            ).json()["task_id"]
            ws.receive_json()
            ws.receive_json()
            ws.send_json({"type": "cancel", "task_id": task})
            assert ws.receive_json()["payload"]["phase"] == "failed"
        assert client.get(f"/api/v1/lessons/{task}").json()["phase"] == "failed"


class TestCorsIsNotWildcard:
    def test_origins_are_explicit(self):
        from app.config import get_settings

        origins = get_settings().cors_origin_list
        assert "*" not in origins
        assert "tauri://localhost" in origins
