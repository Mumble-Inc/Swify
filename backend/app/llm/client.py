"""One OpenRouter client for every model call Swify makes.

Replaces six modules that each re-implemented request building, model fallback, and
error formatting (`openrouter_client`, `openrouter_resilient`, `openrouter_attempts`,
`openrouter_catalog`, `openrouter_errors`, `openrouter_text`).

Availability is explicit: with no API key configured, `available()` is False and
callers take their deterministic path rather than waiting on a request that cannot
succeed.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


@dataclass
class LlmResult:
    text: str = ""
    model: str = ""
    ok: bool = False
    #: Diagnostic reason; never surfaced to users verbatim.
    error: str = ""
    elapsed_ms: float = 0.0
    attempts: list[dict[str, Any]] = field(default_factory=list)


def _api_key() -> str:
    return (get_settings().openrouter_api_key or "").strip()


def available() -> bool:
    """True when a model call can plausibly succeed."""
    return bool(_api_key())


def _models(configured: str, fallbacks: str) -> list[str]:
    ordered = [configured.strip()] + [m.strip() for m in fallbacks.split(",")]
    seen: set[str] = set()
    out: list[str] = []
    for model in ordered:
        if model and model not in seen:
            seen.add(model)
            out.append(model)
    return out


def _image_media_type(image: bytes) -> str:
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image[:4] == b"RIFF" and image[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def _user_content(prompt: str, image: bytes | None) -> Any:
    if image is None:
        return prompt
    encoded = base64.standard_b64encode(image).decode("ascii")
    return [
        {"type": "text", "text": prompt},
        {
            "type": "image_url",
            "image_url": {"url": f"data:{_image_media_type(image)};base64,{encoded}"},
        },
    ]


async def complete(
    *,
    system: str,
    prompt: str,
    image: bytes | None = None,
    models: list[str] | None = None,
    timeout_seconds: float | None = None,
    temperature: float = 0.1,
    client: httpx.AsyncClient | None = None,
) -> LlmResult:
    """Try each model in order and return the first usable response."""
    import time

    started = time.perf_counter()
    key = _api_key()
    if not key:
        return LlmResult(ok=False, error="no_api_key")

    settings = get_settings()
    candidates = models or _models(
        settings.vlm_model if image is not None else settings.text_model,
        settings.model_fallbacks,
    )
    timeout = timeout_seconds or settings.model_timeout_seconds

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        # OpenRouter attributes usage to these; both are non-secret identifiers.
        "HTTP-Referer": "https://swify.app",
        "X-Title": "Swify",
    }

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=timeout)

    attempts: list[dict[str, Any]] = []
    try:
        for model in candidates:
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": _user_content(prompt, image)},
                ],
                "temperature": temperature,
                "max_tokens": settings.max_model_output_tokens,
            }
            try:
                response = await client.post(CHAT_URL, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
            except httpx.HTTPStatusError as exc:
                attempts.append({"model": model, "status": exc.response.status_code})
                logger.warning(
                    "model %s returned HTTP %s", model, exc.response.status_code
                )
                continue
            except Exception as exc:  # network, timeout, malformed JSON
                attempts.append({"model": model, "error": type(exc).__name__})
                logger.warning("model %s request failed: %s", model, type(exc).__name__)
                continue

            text = _extract_text(data)
            if text:
                logger.info(
                    "model_call model=%s elapsed_ms=%s",
                    model,
                    round((time.perf_counter() - started) * 1000, 2),
                )
                return LlmResult(
                    text=text,
                    model=model,
                    ok=True,
                    elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
                    attempts=attempts,
                )
            attempts.append({"model": model, "error": "empty_response"})
    finally:
        if owns_client:
            await client.aclose()

    return LlmResult(
        ok=False,
        error="all_models_failed",
        elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
        attempts=attempts,
    )


def _extract_text(data: dict[str, Any]) -> str:
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""
    if isinstance(content, list):
        content = "\n".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    return str(content).strip()
