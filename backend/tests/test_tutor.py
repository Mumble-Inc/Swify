"""Conversational tutor / intent normalization."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from app.ai.router import bundle_for_goal
from app.ai.scenarios import is_google_search_demo
from app.ai.tutor.heuristic import normalize_heuristic
from app.ai.tutor.parse import parse_tutor_turn
from app.ai.tutor.service import normalize_tutoring_request
from app.config import get_settings


@pytest.fixture(autouse=True)
def _heuristic_tutor(monkeypatch):
    monkeypatch.setenv("SWIFY_TUTOR_PROVIDER", "heuristic")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_how_do_i_google_something():
    turn = await normalize_tutoring_request("How do I Google something?")
    assert "walk you through" in turn.response.lower()
    assert turn.goal == "Search for something using Google"
    assert turn.scenario_id == "google_search"
    assert bundle_for_goal(turn.goal).scenario_id == "google_search"


@pytest.mark.asyncio
async def test_show_me_how_to_search_google():
    turn = await normalize_tutoring_request("Can you show me how to search Google?")
    assert turn.goal == "Search for something using Google"
    assert is_google_search_demo(turn.goal)


@pytest.mark.asyncio
async def test_legacy_teach_me_google_passthrough(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    goal = "Teach me how to search Google"
    task = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": goal},
    ).json()
    assert task["goal"] == goal
    assert task["scenario_id"] == "google_search"
    started = client.post(f"/api/v1/tasks/{task['task_id']}/start").json()
    assert len(started["steps"]) == 2
    assert started["steps"][0]["title"] == "Focus the Google search box"


@pytest.mark.asyncio
async def test_ambiguous_request_clarification(client):
    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    response = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "help"},
    )
    assert response.status_code == 400
    assert "step by step" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_malformed_llm_falls_back_to_heuristic(monkeypatch):
    monkeypatch.setenv("SWIFY_TUTOR_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    get_settings.cache_clear()

    with patch(
        "app.ai.tutor.openrouter_tutor.openrouter_chat_completion",
        new=AsyncMock(return_value="not json at all"),
    ):
        turn = await normalize_tutoring_request("How do I Google something?")
    assert turn.goal == "Search for something using Google"


@pytest.mark.asyncio
async def test_openrouter_parses_structured_json(monkeypatch):
    monkeypatch.setenv("SWIFY_TUTOR_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    get_settings.cache_clear()

    payload = json.dumps(
        {
            "response": "Happy to help!",
            "goal": "Search for something using Google",
            "scenario": "google_search",
            "needs_clarification": False,
        }
    )
    with patch(
        "app.ai.tutor.openrouter_tutor.openrouter_chat_completion",
        new=AsyncMock(return_value=payload),
    ):
        turn = await normalize_tutoring_request("How do I Google something?")
    assert turn.response == "Happy to help!"
    assert turn.goal == "Search for something using Google"


def test_parse_tutor_turn_rejects_missing_goal():
    assert parse_tutor_turn('{"response": "hi", "goal": null, "needs_clarification": true}') is not None
    assert parse_tutor_turn('{"response": "hi"}') is None


def test_heuristic_preserves_generic_goals():
    turn = normalize_heuristic("Build a desktop overlay prototype")
    assert turn.goal == "Build a desktop overlay prototype"
    assert not turn.needs_clarification
