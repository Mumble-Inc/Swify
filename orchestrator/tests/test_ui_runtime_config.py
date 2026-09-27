from __future__ import annotations

from fastapi.testclient import TestClient

from ui.runtime_config import RUNTIME
from ui.server import app


def test_settings_roundtrip():
    RUNTIME.reset_for_tests()
    client = TestClient(app)
    res = client.get("/api/settings")
    assert res.status_code == 200
    body = res.json()
    assert "cursor_model" in body
    assert body["max_concurrent_agents"] == 3
    put = client.put(
        "/api/settings",
        json={"cursor_model": "gpt-5", "max_concurrent_agents": 2},
    )
    assert put.status_code == 200
    assert put.json()["cursor_model"] == "gpt-5"
    assert put.json()["max_concurrent_agents"] == 2
