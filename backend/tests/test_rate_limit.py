"""Rate limits stay inside one process and do not break a normal lesson."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from tests.conftest import DISPLAY, safari_snapshot


def _observation() -> dict:
    return {
        "observation_id": "obs-1",
        "ax": safari_snapshot().model_dump(mode="json"),
        "display": DISPLAY.model_dump(mode="json"),
    }


def test_lesson_start_returns_429_when_the_minute_budget_is_spent(monkeypatch) -> None:
    monkeypatch.setenv("SWIFY_RATE_LESSON_PER_MINUTE", "1")
    get_settings.cache_clear()
    client = TestClient(create_app())
    try:
        session = client.post("/api/v1/sessions").json()["id"]
        first = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": "use google to find information",
                "observation": _observation(),
            },
        )
        second = client.post(
            "/api/v1/lessons",
            json={
                "session_id": session,
                "goal": "use google to find information",
                "observation": _observation(),
            },
        )
        assert first.status_code == 201
        assert second.status_code == 429
        assert second.headers["retry-after"] == "60"
    finally:
        get_settings.cache_clear()


def test_oversized_lesson_body_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("SWIFY_MAX_HTTP_BODY_BYTES", "64")
    get_settings.cache_clear()
    client = TestClient(create_app())
    try:
        response = client.post(
            "/api/v1/lessons",
            content=b'{"goal":"' + (b"x" * 200) + b'"}',
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 413
        assert response.json()["detail"] == "Request too large"
    finally:
        get_settings.cache_clear()
