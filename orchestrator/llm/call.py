"""Invoke LLM providers with optional role hint (backward compatible)."""

from __future__ import annotations

import inspect
from typing import Any

from pydantic import BaseModel

from llm.protocol import LLMProvider, Message


def complete_structured(
    llm: LLMProvider,
    messages: list[Message],
    schema: type[BaseModel],
    *,
    role: str | None = None,
    temperature: float | None = None,
) -> BaseModel:
    kwargs: dict[str, Any] = {}
    if temperature is not None:
        kwargs["temperature"] = temperature
    sig = inspect.signature(llm.complete_structured)
    if role is not None and "role" in sig.parameters:
        kwargs["role"] = role
    return llm.complete_structured(messages, schema, **kwargs)
