"""OpenRouter vision-language model provider (resilient free-model rotation)."""

from __future__ import annotations

from app.ai.vision.providers.openrouter_client import build_chat_payload, image_media_type
from app.ai.vision.providers.openrouter_resilient import ResilientOpenRouterVisionLanguageModel

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterVisionLanguageModel(ResilientOpenRouterVisionLanguageModel):
    """Backward-compatible name; uses free-model fallback rotation."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
        http_referer: str = "https://swify.local",
        app_title: str = "Swify Backend",
        strict_http_errors: bool = False,
        candidate_models: list[str] | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key,
            primary_model=model,
            timeout_seconds=timeout_seconds,
            http_referer=http_referer,
            app_title=app_title,
            strict_http_errors=strict_http_errors,
            candidate_models=candidate_models,
        )
        self._model = model

    @property
    def model(self) -> str:
        return self._model
