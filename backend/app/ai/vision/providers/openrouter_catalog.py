"""Discover free vision-capable models from OpenRouter (cached, in-memory only)."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
_CACHE_TTL_SECONDS = 300.0
_cache: tuple[float, list[str]] | None = None


def clear_openrouter_catalog_cache() -> None:
    global _cache
    _cache = None


def _is_zero_price(value: Any) -> bool:
    if value is None:
        return False
    try:
        return float(value) == 0.0
    except (TypeError, ValueError):
        return str(value).strip() == "0"


def is_free_vision_model(entry: dict[str, Any]) -> bool:
    """True when model is free (prompt+completion) and accepts image input."""
    if not isinstance(entry, dict):
        return False
    if entry.get("hidden") is True:
        return False
    pricing = entry.get("pricing") or {}
    if not (_is_zero_price(pricing.get("prompt")) and _is_zero_price(pricing.get("completion"))):
        return False
    arch = entry.get("architecture") or {}
    modalities = arch.get("input_modalities") or []
    return "image" in modalities


def order_free_vision_model_ids(model_ids: list[str]) -> list[str]:
    """Explicit free models first; ``openrouter/free`` router last."""
    explicit = sorted({m for m in model_ids if m and m != "openrouter/free"})
    ordered = explicit
    if "openrouter/free" in model_ids:
        ordered = explicit + ["openrouter/free"]
    return ordered


def filter_free_vision_models(catalog: list[dict[str, Any]]) -> list[str]:
    ids = [str(m.get("id", "")).strip() for m in catalog if is_free_vision_model(m)]
    return order_free_vision_model_ids([mid for mid in ids if mid])


async def fetch_free_vision_model_ids() -> list[str]:
    """Fetch and cache free vision model ids from OpenRouter (no API key required)."""
    global _cache
    now = time.monotonic()
    if _cache is not None and (now - _cache[0]) < _CACHE_TTL_SECONDS:
        return list(_cache[1])

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(OPENROUTER_MODELS_URL)
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:
        logger.warning("OpenRouter model catalog fetch failed: %s", exc)
        if _cache is not None:
            return list(_cache[1])
        return []

    data = payload.get("data") if isinstance(payload, dict) else []
    if not isinstance(data, list):
        data = []
    ids = filter_free_vision_models(data)
    _cache = (now, ids)
    return list(ids)


def dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


async def resolve_vlm_model_candidates(
    *,
    primary_model: str,
    explicit_fallbacks: str = "",
) -> list[str]:
    """Primary model first, then explicit fallbacks or dynamically discovered free models."""
    primary = (primary_model or "").strip()
    if not primary:
        return []

    explicit = (explicit_fallbacks or "").strip()
    if explicit:
        extras = [part.strip() for part in explicit.split(",") if part.strip()]
        return dedupe_preserve_order([primary] + extras)

    discovered = await fetch_free_vision_model_ids()
    return dedupe_preserve_order([primary] + [m for m in discovered if m != primary])


async def resolve_vlm_model_candidates_from_settings() -> list[str]:
    settings = get_settings()
    return await resolve_vlm_model_candidates(
        primary_model=settings.vlm_model,
        explicit_fallbacks=getattr(settings, "vlm_free_fallbacks", "") or "",
    )
