"""OpenRouter OpenAI-compatible chat completions API."""

from __future__ import annotations

import json
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from llm.errors import (
    LLMConnectionError,
    LLMEmptyResponseError,
    LLMHTTPError,
    LLMInvalidJSONError,
    LLMProviderError,
    LLMSchemaValidationError,
    LLMTimeoutError,
)
from llm.protocol import Message
from llm.timeouts import OPENROUTER_TIMEOUT

DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterProvider:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        base_url: str = DEFAULT_OPENROUTER_BASE_URL,
        timeout: httpx.Timeout | float | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("OpenRouter API key is required.")
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._base_url = base_url.rstrip("/")
        if timeout is None:
            self._timeout = OPENROUTER_TIMEOUT
        elif isinstance(timeout, httpx.Timeout):
            self._timeout = timeout
        else:
            self._timeout = httpx.Timeout(timeout)

    @property
    def model(self) -> str:
        return self._model

    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> BaseModel:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": _messages_for_structured(messages, schema),
            "response_format": {"type": "json_object"},
        }
        if temperature is not None:
            payload["temperature"] = temperature

        data = self._post_chat_completions(payload)
        content = _extract_message_content(data)
        if not content:
            raise LLMEmptyResponseError(
                "OpenRouter returned empty content",
                model=self._model,
            )
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMInvalidJSONError(
                f"OpenRouter returned non-JSON content: {content[:200]}",
                model=self._model,
            ) from exc
        try:
            return schema.model_validate(parsed)
        except ValidationError as exc:
            raise LLMSchemaValidationError(
                f"OpenRouter JSON did not match schema: {exc}",
                model=self._model,
            ) from exc

    def complete_text(
        self,
        messages: list[Message],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [m.model_dump() for m in messages],
        }
        if temperature is not None:
            payload["temperature"] = temperature

        data = self._post_chat_completions(payload)
        content = _extract_message_content(data)
        if not content:
            raise LLMEmptyResponseError(
                "OpenRouter returned empty content",
                model=self._model,
            )
        return content

    def _post_chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = httpx.post(
                f"{self._base_url}/chat/completions",
                headers=_request_headers(self._api_key),
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(f"OpenRouter request timed out: {exc}", model=self._model) from exc
        except httpx.ConnectError as exc:
            raise LLMConnectionError(f"OpenRouter connection error: {exc}", model=self._model) from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"OpenRouter network error: {exc}", model=self._model) from exc

        if response.status_code >= 400:
            raise openrouter_http_error(response, model=self._model)
        try:
            data = response.json()
        except json.JSONDecodeError as exc:
            raise LLMProviderError(
                f"OpenRouter HTTP {response.status_code}: non-JSON response body",
                model=self._model,
            ) from exc
        if not isinstance(data, dict):
            raise LLMProviderError("OpenRouter returned unexpected response shape", model=self._model)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMEmptyResponseError("OpenRouter returned empty choices", model=self._model)
        return data


def _request_headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def openrouter_http_error(response: httpx.Response, *, model: str | None = None) -> LLMHTTPError:
    detail = format_openrouter_error_body(response)
    return LLMHTTPError(
        f"OpenRouter HTTP {response.status_code}: {detail}",
        status_code=response.status_code,
        model=model,
    )


def format_openrouter_error_body(response: httpx.Response) -> str:
    raw = (response.text or "").strip()
    if not raw:
        return "(empty response body)"
    try:
        parsed = response.json()
    except json.JSONDecodeError:
        return raw[:2000]
    if not isinstance(parsed, dict):
        return raw[:2000]

    error = parsed.get("error")
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str) and message.strip():
            code = error.get("code")
            if code is not None:
                return f"{message} (code={code})"
            return message
        return json.dumps(error, separators=(",", ":"))[:2000]
    if isinstance(error, str) and error.strip():
        return error[:2000]

    for key in ("message", "detail"):
        value = parsed.get(key)
        if isinstance(value, str) and value.strip():
            return value[:2000]

    return json.dumps(parsed, separators=(",", ":"))[:2000]


def _messages_for_structured(
    messages: list[Message],
    schema: type[BaseModel],
) -> list[dict[str, str]]:
    schema_json = json.dumps(schema.model_json_schema(), separators=(",", ":"))
    hint = Message(
        role="user",
        content=(
            "Respond with a single JSON object only (no markdown fences). "
            f"The JSON must validate against this schema: {schema_json}"
        ),
    )
    return [m.model_dump() for m in messages] + [hint.model_dump()]


def _extract_message_content(data: dict[str, Any]) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return ""
