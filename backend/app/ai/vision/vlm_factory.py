"""Construct VLM providers from environment configuration."""

from __future__ import annotations

import os

from app.ai.vision.providers.mock import MockVisionLanguageModel
from app.ai.vision.providers.openrouter import OpenRouterVisionLanguageModel
from app.ai.vision.vlm_protocol import VisionLanguageModel
from app.config import get_settings


def get_vlm_provider(*, strict_http_errors: bool = False) -> VisionLanguageModel | None:
    settings = get_settings()
    provider = (settings.vlm_provider or "").strip().lower()
    if not provider:
        return None
    if provider == "mock":
        return MockVisionLanguageModel()
    if provider == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            return None
        model = (settings.vlm_model or "").strip()
        if not model:
            return None
        return OpenRouterVisionLanguageModel(
            api_key=api_key,
            model=model,
            strict_http_errors=strict_http_errors,
            candidate_models=None,
        )
    return None
