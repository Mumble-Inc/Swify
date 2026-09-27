"""Resolve natural-language requests into tutoring goals."""

from __future__ import annotations

import logging
import os

from app.ai.tutor.heuristic import normalize_heuristic
from app.ai.tutor.models import TutorTurnResult
from app.ai.tutor.openrouter_tutor import OpenRouterConversationalTutor
from app.config import get_settings

logger = logging.getLogger(__name__)


async def normalize_tutoring_request(user_request: str) -> TutorTurnResult:
    """Produce conversational response + normalized goal for the task engine."""
    raw = (user_request or "").strip()
    settings = get_settings()
    provider = (settings.tutor_provider or "heuristic").strip().lower()

    if provider in {"", "off", "disabled", "none"}:
        if not raw:
            return TutorTurnResult(
                response="What would you like help learning on your computer?",
                goal=None,
                needs_clarification=True,
            )
        return TutorTurnResult(response="", goal=raw, needs_clarification=False)

    if provider == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        model = (settings.tutor_model or "openrouter/free").strip()
        if api_key and model:
            tutor = OpenRouterConversationalTutor(
                api_key=api_key,
                model=model,
                timeout_seconds=settings.tutor_timeout_seconds,
            )
            llm_result = await tutor.normalize(raw)
            if llm_result is not None:
                return llm_result
            logger.info("OpenRouter tutor unavailable or malformed; using heuristic fallback")

    return normalize_heuristic(raw)
