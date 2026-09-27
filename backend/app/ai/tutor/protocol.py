"""Conversational tutor / intent normalizer interface."""

from __future__ import annotations

from typing import Protocol

from app.ai.tutor.models import TutorTurnResult


class ConversationalTutor(Protocol):
    async def normalize(self, user_request: str) -> TutorTurnResult | None:
        """Return structured intent, or None to defer to another provider."""
