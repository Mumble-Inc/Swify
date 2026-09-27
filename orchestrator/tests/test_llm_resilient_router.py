from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from events import RunEvent
from llm.errors import LLMAllModelsFailedError, LLMUsageTrace
from llm.health import MODEL_HEALTH
from llm.protocol import Message
from llm.resilient import ResilientLLMProvider, classify_llm_error
from state.models import PlanOutput, ReviewOutput, RunConfig, Task, TaskStatus


def _mock_response(payload: dict, *, status_code: int = 200) -> MagicMock:
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    response.text = json.dumps(payload)
    response.json = MagicMock(return_value=payload)
    return response


@pytest.fixture(autouse=True)
def reset_health():
    MODEL_HEALTH.reset_for_tests()
    yield
    MODEL_HEALTH.reset_for_tests()


def _config(*, fallbacks: list[str] | None = None, auto: bool = True) -> RunConfig:
    return RunConfig(
        repo_root=".",
        llm_provider_name="openrouter",
        openrouter_api_key="sk-or-test-key",
        openrouter_model="model-a",
        openrouter_fallback_models=fallbacks or ["model-b", "model-c"],
        auto_fallback_enabled=auto,
    )


class _Sink:
    def __init__(self) -> None:
        self.events: list[RunEvent] = []

    def publish(self, event: RunEvent) -> None:
        self.events.append(event)


def _plan_json() -> dict:
    task = Task(
        id="t1",
        title="Do thing",
        description="desc",
        acceptance_criteria="ok",
        related_paths=["backend/app/main.py"],
        status=TaskStatus.PENDING,
    )
    return PlanOutput(tasks=[task]).model_dump(mode="json")


@patch("llm.openrouter.httpx.post")
def test_primary_success(mock_post):
    mock_post.return_value = _mock_response(
        {"choices": [{"message": {"content": json.dumps(_plan_json())}}]}
    )
    sink = _Sink()
    router = ResilientLLMProvider(_config(), event_sink=sink, run_id="run-1")
    out = router.complete_structured([Message(role="user", content="plan")], PlanOutput, role="planner")
    assert isinstance(out, PlanOutput)
    assert mock_post.call_count == 1
    assert sink.events[0].type == "llm_attempt_started"
    assert any(e.type == "llm_attempt_succeeded" for e in sink.events)


@patch("llm.openrouter.httpx.post")
def test_primary_timeout_then_fallback(mock_post):
    def side_effect(*_args, **_kwargs):
        raise httpx.ReadTimeout("read timed out")

    mock_post.side_effect = side_effect
    sink = _Sink()
    router = ResilientLLMProvider(_config(fallbacks=["model-b"]), event_sink=sink)
    with pytest.raises(LLMAllModelsFailedError):
        router.complete_structured([Message(role="user", content="x")], PlanOutput, role="planner")
    assert mock_post.call_count >= 2
    assert any(e.type == "llm_fallback_started" for e in sink.events)


@patch("llm.openrouter.httpx.post")
def test_empty_response_then_fallback_success(mock_post):
    calls = {"n": 0}

    def side_effect(*_args, **kwargs):
        calls["n"] += 1
        model = kwargs["json"]["model"]
        if model == "model-a":
            return _mock_response({"choices": [{"message": {"content": ""}}]})
        return _mock_response(
            {"choices": [{"message": {"content": json.dumps(_plan_json())}}]}
        )

    mock_post.side_effect = side_effect
    router = ResilientLLMProvider(_config(fallbacks=["model-b"]))
    out = router.complete_structured([Message(role="user", content="x")], PlanOutput, role="planner")
    assert isinstance(out, PlanOutput)
    assert calls["n"] >= 2


@patch("llm.openrouter.httpx.post")
def test_invalid_json_then_fallback(mock_post):
    def side_effect(*_args, **kwargs):
        model = kwargs["json"]["model"]
        if model == "model-a":
            return _mock_response({"choices": [{"message": {"content": "not-json"}}]})
        body = ReviewOutput(approved=True, summary="ok", issues=[])
        return _mock_response({"choices": [{"message": {"content": body.model_dump_json()}}]})

    mock_post.side_effect = side_effect
    router = ResilientLLMProvider(_config(fallbacks=["model-b"]))
    out = router.complete_structured([Message(role="user", content="x")], ReviewOutput, role="reviewer")
    assert out.approved is True


@patch("llm.openrouter.httpx.post")
def test_http_429_then_fallback(mock_post):
    def side_effect(*_args, **kwargs):
        model = kwargs["json"]["model"]
        if model == "model-a":
            return _mock_response({"error": {"message": "rate"}}, status_code=429)
        body = ReviewOutput(approved=True, summary="ok", issues=[])
        return _mock_response({"choices": [{"message": {"content": body.model_dump_json()}}]})

    mock_post.side_effect = side_effect
    router = ResilientLLMProvider(_config(fallbacks=["model-b"]))
    out = router.complete_structured([Message(role="user", content="x")], ReviewOutput, role="reviewer")
    assert out.approved is True


@patch("llm.openrouter.httpx.post")
def test_all_models_fail_aggregate(mock_post):
    mock_post.return_value = _mock_response({"error": {"message": "bad"}}, status_code=500)
    sink = _Sink()
    router = ResilientLLMProvider(_config(fallbacks=["model-b"]), event_sink=sink)
    with pytest.raises(LLMAllModelsFailedError) as exc:
        router.complete_structured([Message(role="user", content="x")], PlanOutput, role="planner")
    assert "model-a" in str(exc.value)
    assert any(e.type == "llm_all_models_failed" for e in sink.events)


@patch("llm.openrouter.httpx.post")
def test_no_infinite_retry_loop(mock_post):
    mock_post.return_value = _mock_response({"choices": [{"message": {"content": ""}}]})
    router = ResilientLLMProvider(_config(fallbacks=["model-b"]))
    with pytest.raises(LLMAllModelsFailedError):
        router.complete_structured([Message(role="user", content="x")], PlanOutput, role="planner")
    # each model: initial + one retry max
    assert mock_post.call_count <= 4


def test_api_key_not_in_usage_trace():
    from llm.errors import LLMAttemptRecord

    trace = LLMUsageTrace()
    trace.add(
        LLMAttemptRecord(
            role="planner",
            model="m",
            attempt=1,
            failure_type="http_error",
            message="failed Bearer sk-or-secret",
            success=False,
        )
    )
    blob = json.dumps(trace.to_dict())
    assert "sk-or-secret" not in blob


def test_classify_timeout():
    err = classify_llm_error(httpx.ReadTimeout("t"), model="m")
    assert err.failure_type == "timeout"


def test_model_cooldown_deprioritizes():
    from llm.health import MODEL_HEALTH

    for _ in range(3):
        MODEL_HEALTH.record_failure("model-a", "timeout")
    chain = MODEL_HEALTH.deprioritize(["model-a", "model-b"])
    assert chain[0] == "model-b"


@patch("llm.openrouter.httpx.post")
def test_event_payload_has_no_api_key(mock_post):
    mock_post.return_value = _mock_response({"error": {"message": "bad"}}, status_code=401)
    sink = _Sink()
    router = ResilientLLMProvider(_config(fallbacks=[]), event_sink=sink, run_id="r1")
    with pytest.raises(LLMAllModelsFailedError):
        router.complete_structured([Message(role="user", content="x")], PlanOutput, role="planner")
    blob = json.dumps([e.model_dump(mode="json") for e in sink.events])
    assert "sk-or-test-key" not in blob


@patch("llm.openrouter.httpx.post")
def test_roles_planner_implementer_reviewer_fixer(mock_post):
    body = ReviewOutput(approved=True, summary="ok", issues=[])
    mock_post.return_value = _mock_response(
        {"choices": [{"message": {"content": body.model_dump_json()}}]}
    )
    router = ResilientLLMProvider(_config(fallbacks=[]))
    for role in ("planner", "implementer", "reviewer", "fixer"):
        router.complete_structured([Message(role="user", content="x")], ReviewOutput, role=role)
