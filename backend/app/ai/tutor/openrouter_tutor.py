"""OpenRouter-backed conversational tutor."""

from __future__ import annotations

import logging

from app.ai.providers.openrouter_text import openrouter_chat_completion
from app.ai.tutor.models import TutorTurnResult
from app.ai.tutor.parse import parse_tutor_turn
from app.ai.tutor.prompt import TUTOR_SYSTEM_PROMPT, build_tutor_user_prompt

logger = logging.getLogger(__name__)


class OpenRouterConversationalTutor:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 45.0,
        http_referer: str = "https://swify.local",
        app_title: str = "Swify Backend",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds
        self._http_referer = http_referer
        self._app_title = app_title

    async def normalize(self, user_request: str) -> TutorTurnResult | None:
        text = await openrouter_chat_completion(
            api_key=self._api_key,
            model=self._model,
            messages=[
                {"role": "system", "content": TUTOR_SYSTEM_PROMPT},
                {"role": "user", "content": build_tutor_user_prompt(user_request)},
            ],
            timeout_seconds=self._timeout,
            http_referer=self._http_referer,
            app_title=self._app_title,
        )
        if not text:
            return None
        parsed = parse_tutor_turn(text)
        if parsed is None:
            logger.info("OpenRouter tutor returned unparsable JSON; falling back to heuristic")
        return parsed
