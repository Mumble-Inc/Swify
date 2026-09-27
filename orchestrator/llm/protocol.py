"""Provider-agnostic LLM interface."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMProvider(Protocol):
    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
    ) -> BaseModel:
        """Return a parsed instance of ``schema``."""

    def complete_text(
        self,
        messages: list[Message],
        *,
        temperature: float | None = None,
    ) -> str:
        """Return plain-text completion."""


class LLMRequestContext(BaseModel):
    """Optional hints for stub/testing without coupling graph nodes to providers."""

    mode: Literal["plan", "implement", "review"] | None = None
    goal: str | None = None
    task_id: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)
