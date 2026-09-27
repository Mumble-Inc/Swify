from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from llm.errors import LLMHTTPError, LLMInvalidJSONError
from llm.factory import create_llm_provider
from llm.openrouter import (
    OpenRouterProvider,
    format_openrouter_error_body,
    openrouter_http_error,
)
from llm.resilient import ResilientLLMProvider
from llm.protocol import Message
from state.models import ReviewOutput, RunConfig


def _mock_response(payload: dict, *, status_code: int = 200, text: str | None = None) -> MagicMock:
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    response.is_success = status_code < 400
    body = text if text is not None else json.dumps(payload)
    response.text = body
    response.json = MagicMock(return_value=payload if text is None else json.loads(body))
    return response


def test_factory_creates_openrouter_provider():
    config = RunConfig(
        repo_root=".",
        llm_provider_name="openrouter",
        openrouter_api_key="test-key",
        openrouter_model="nvidia/nemotron-3-ultra:free",
    )
    provider = create_llm_provider(config)
    assert isinstance(provider, ResilientLLMProvider)


def test_factory_openrouter_requires_api_key():
    config = RunConfig(
        repo_root=".",
        llm_provider_name="openrouter",
        openrouter_api_key="",
    )
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        create_llm_provider(config)


@patch("llm.openrouter.httpx.post")
def test_complete_structured_parses_openai_style_response(mock_post):
    body = ReviewOutput(approved=True, summary="ok", issues=[])
    mock_post.return_value = _mock_response(
        {
            "choices": [
                {"message": {"content": body.model_dump_json()}},
            ]
        }
    )

    provider = OpenRouterProvider(api_key="sk-test", model="nvidia/nemotron-3-ultra:free")
    result = provider.complete_structured(
        [Message(role="user", content="review")],
        ReviewOutput,
    )

    assert isinstance(result, ReviewOutput)
    assert result.approved is True
    mock_post.assert_called_once()
    call_kwargs = mock_post.call_args.kwargs
    assert call_kwargs["headers"]["Authorization"] == "Bearer sk-test"
    payload = call_kwargs["json"]
    assert payload["model"] == "nvidia/nemotron-3-ultra:free"
    assert payload["response_format"] == {"type": "json_object"}
    assert "json_schema" not in json.dumps(payload)
    assert any("schema" in m["content"].lower() for m in payload["messages"])


@patch("llm.openrouter.httpx.post")
def test_complete_text_returns_message_content(mock_post):
    mock_post.return_value = _mock_response(
        {"choices": [{"message": {"content": "hello from openrouter"}}]}
    )

    provider = OpenRouterProvider(api_key="sk-test", model="test/model")
    text = provider.complete_text([Message(role="user", content="hi")])

    assert text == "hello from openrouter"
    assert "response_format" not in mock_post.call_args.kwargs["json"]


@patch("llm.openrouter.httpx.post")
def test_complete_structured_raises_on_invalid_json(mock_post):
    mock_post.return_value = _mock_response(
        {"choices": [{"message": {"content": "not json"}}]}
    )

    provider = OpenRouterProvider(api_key="sk-test", model="test/model")
    with pytest.raises(LLMInvalidJSONError, match="non-JSON"):
        provider.complete_structured([Message(role="user", content="x")], ReviewOutput)


@patch("llm.openrouter.httpx.post")
def test_http_400_includes_error_body_in_exception(mock_post):
    error_payload = {
        "error": {
            "message": "response_format.json_schema is not supported for this model",
            "code": 400,
        }
    }
    mock_post.return_value = _mock_response(error_payload, status_code=400)

    provider = OpenRouterProvider(api_key="sk-test", model="nvidia/nemotron-3-ultra:free")
    with pytest.raises(LLMHTTPError, match="OpenRouter HTTP 400") as exc_info:
        provider.complete_text([Message(role="user", content="hi")])

    assert "json_schema is not supported" in str(exc_info.value)
    mock_post.return_value.raise_for_status.assert_not_called()


def test_format_openrouter_error_body_from_json():
    response = MagicMock(spec=httpx.Response)
    response.text = json.dumps({"error": {"message": "invalid model", "code": 400}})
    response.json = MagicMock(return_value={"error": {"message": "invalid model", "code": 400}})
    assert "invalid model" in format_openrouter_error_body(response)


def test_openrouter_http_error_wraps_body():
    response = MagicMock(spec=httpx.Response)
    response.status_code = 400
    response.text = '{"error":{"message":"bad request"}}'
    response.json = MagicMock(return_value={"error": {"message": "bad request"}})
    err = openrouter_http_error(response)
    assert "HTTP 400" in str(err)
    assert "bad request" in str(err)


def test_config_default_openrouter_model(monkeypatch):
    monkeypatch.delenv("ORCHESTRATOR_OPENROUTER_MODEL", raising=False)
    monkeypatch.setenv("ORCHESTRATOR_LLM_PROVIDER", "stub")
    from config import load_config

    config = load_config()
    assert config.openrouter_model == "nvidia/nemotron-3-ultra-550b-a55b:free"
