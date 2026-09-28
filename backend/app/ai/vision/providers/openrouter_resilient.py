"""Resilient OpenRouter VLM — rotate free vision models on 402/403/404/429/5xx."""

from __future__ import annotations

import asyncio
import logging

import httpx

from app.ai.vision.elements import DetectedUIElement
from app.ai.vision.providers.openrouter_attempts import VlmAttempt, VlmAttemptLog
from app.ai.vision.providers.openrouter_catalog import resolve_vlm_model_candidates_from_settings
from app.ai.vision.providers.openrouter_client import build_chat_payload, call_openrouter_vlm
from app.ai.vision.providers.openrouter_errors import OpenRouterVlmExhaustedError

logger = logging.getLogger(__name__)

# Per-model: one immediate retry on 5xx only (same screenshot).
_MAX_5XX_RETRIES_PER_MODEL = 1
_5XX_BACKOFF_SECONDS = 0.25


def _should_try_next_model(http_status: int | None) -> bool:
    if http_status is None:
        return True
    if http_status in {402, 403, 404, 429}:
        return True
    if http_status >= 500:
        return True
    return False


class ResilientOpenRouterVisionLanguageModel:
    def __init__(
        self,
        *,
        api_key: str,
        primary_model: str,
        timeout_seconds: float = 60.0,
        http_referer: str = "https://swify.local",
        app_title: str = "Swify Backend",
        strict_http_errors: bool = False,
        candidate_models: list[str] | None = None,
    ) -> None:
        self._api_key = api_key
        self._primary_model = primary_model
        self._timeout = timeout_seconds
        self._http_referer = http_referer
        self._app_title = app_title
        self._strict_http_errors = strict_http_errors
        self._candidate_models_override = candidate_models
        self.attempt_log = VlmAttemptLog()
        self._accumulate_vlm_attempt_trace = False
        self.last_page_context: dict | None = None

    def begin_vlm_attempt_trace(self) -> None:
        """Reset trace and append across multiple ``analyze_screen`` calls (live harness)."""
        self._accumulate_vlm_attempt_trace = True
        self.attempt_log = VlmAttemptLog()

    def end_vlm_attempt_trace(self) -> None:
        self._accumulate_vlm_attempt_trace = False

    def build_chat_payload(
        self,
        image: bytes,
        *,
        goal: str,
        step_title: str,
        step_description: str,
        image_width: int,
        image_height: int,
    ) -> dict:
        return build_chat_payload(
            self._primary_model,
            image,
            goal=goal,
            step_title=step_title,
            step_description=step_description,
            image_width=image_width,
            image_height=image_height,
        )

    async def analyze_screen(
        self,
        image: bytes,
        *,
        goal: str,
        step_title: str,
        step_description: str,
        image_width: int,
        image_height: int,
    ) -> list[DetectedUIElement]:
        if not image:
            return []

        if not self._accumulate_vlm_attempt_trace:
            self.attempt_log = VlmAttemptLog()
        self.last_page_context = None
        if self._candidate_models_override is not None:
            candidates = list(self._candidate_models_override)
        else:
            candidates = await resolve_vlm_model_candidates_from_settings()

        if not candidates:
            candidates = [self._primary_model]

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for index, model_id in enumerate(candidates):
                logger.info("[vlm] trying %s", model_id)
                next_model = candidates[index + 1] if index + 1 < len(candidates) else None

                result = await self._call_with_bounded_5xx_retry(
                    client=client,
                    model_id=model_id,
                    image=image,
                    goal=goal,
                    step_title=step_title,
                    step_description=step_description,
                    image_width=image_width,
                    image_height=image_height,
                )

                if result.success and result.elements:
                    self.attempt_log.attempts.append(
                        VlmAttempt(model=model_id, outcome="success")
                    )
                    self.attempt_log.success_model = model_id
                    self.last_page_context = getattr(result, "page", None)
                    logger.info("[vlm] success (%s)", model_id)
                    return result.elements

                reason = result.error_reason or "unknown failure"
                attempt = VlmAttempt(
                    model=model_id,
                    outcome="failed",
                    http_status=result.http_status,
                    reason=reason,
                    next_model=next_model,
                )
                self.attempt_log.attempts.append(attempt)

                if result.http_status == 429:
                    logger.info("[vlm] 429 rate limited")
                elif result.http_status == 402:
                    logger.info("[vlm] 402 payment required")
                elif result.http_status in {403, 404}:
                    logger.info("[vlm] %s unavailable", result.http_status)
                elif result.http_status and result.http_status >= 500:
                    logger.info("[vlm] %s server error", result.http_status)
                else:
                    logger.info("[vlm] failed: %s", reason)

                if next_model:
                    logger.info("[vlm] trying %s", next_model)

                if not _should_try_next_model(result.http_status) and result.http_status:
                    break

        logger.info("[vlm] all free model candidates failed")

        if self._strict_http_errors:
            lines = self.attempt_log.format_lines()
            raise OpenRouterVlmExhaustedError("\n".join(lines), attempts=self.attempt_log.attempts)

        return []

    async def _call_with_bounded_5xx_retry(
        self,
        *,
        client: httpx.AsyncClient,
        model_id: str,
        image: bytes,
        goal: str,
        step_title: str,
        step_description: str,
        image_width: int,
        image_height: int,
    ):
        retries = 0
        last = await call_openrouter_vlm(
            api_key=self._api_key,
            model=model_id,
            image=image,
            goal=goal,
            step_title=step_title,
            step_description=step_description,
            image_width=image_width,
            image_height=image_height,
            timeout_seconds=self._timeout,
            http_referer=self._http_referer,
            app_title=self._app_title,
            client=client,
        )
        while (
            last.http_status is not None
            and last.http_status >= 500
            and retries < _MAX_5XX_RETRIES_PER_MODEL
        ):
            retries += 1
            await asyncio.sleep(_5XX_BACKOFF_SECONDS)
            last = await call_openrouter_vlm(
                api_key=self._api_key,
                model=model_id,
                image=image,
                goal=goal,
                step_title=step_title,
                step_description=step_description,
                image_width=image_width,
                image_height=image_height,
                timeout_seconds=self._timeout,
                http_referer=self._http_referer,
                app_title=self._app_title,
                client=client,
            )
        return last
