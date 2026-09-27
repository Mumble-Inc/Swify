"""Ollama HTTP API provider."""

from __future__ import annotations

import json

import httpx
from pydantic import BaseModel, ValidationError

from llm.protocol import Message


class OllamaProvider:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        timeout_seconds: float = 120.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_seconds

    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> BaseModel:
        payload: dict[str, object] = {
            "model": self._model,
            "messages": [m.model_dump() for m in messages],
            "stream": False,
            "format": schema.model_json_schema(),
        }
        if temperature is not None:
            payload["options"] = {"temperature": temperature}

        response = httpx.post(
            f"{self._base_url}/api/chat",
            json=payload,
            timeout=self._timeout,
        )
        response.raise_for_status()
        data = response.json()
        content = data.get("message", {}).get("content", "")
        if not content:
            raise RuntimeError("Ollama returned empty content")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Ollama returned non-JSON content: {content[:200]}") from exc
        try:
            return schema.model_validate(parsed)
        except ValidationError as exc:
            raise RuntimeError(f"Ollama JSON did not match schema: {exc}") from exc

    def complete_text(
        self,
        messages: list[Message],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> str:
        payload: dict[str, object] = {
            "model": self._model,
            "messages": [m.model_dump() for m in messages],
            "stream": False,
        }
        if temperature is not None:
            payload["options"] = {"temperature": temperature}

        response = httpx.post(
            f"{self._base_url}/api/chat",
            json=payload,
            timeout=self._timeout,
        )
        response.raise_for_status()
        data = response.json()
        content = data.get("message", {}).get("content", "")
        if not content:
            raise RuntimeError("Ollama returned empty content")
        return content
