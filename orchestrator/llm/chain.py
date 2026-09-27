"""OpenRouter primary + fallback model chains."""

from __future__ import annotations

from state.models import RunConfig

DEFAULT_OPENROUTER_FALLBACK_MODELS: tuple[str, ...] = (
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "nvidia/nemotron-3-super-120b-a12b:free",
    "qwen/qwen3.8-27b:free",
    "cohere/north-mini-code:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "openrouter/free",
)


def build_openrouter_model_chain(config: RunConfig) -> list[str]:
    """Ordered unique models: primary first, then configured fallbacks."""
    primary = (config.openrouter_model or "").strip()
    fallbacks = [m.strip() for m in (config.openrouter_fallback_models or []) if m.strip()]
    if not fallbacks:
        fallbacks = list(DEFAULT_OPENROUTER_FALLBACK_MODELS)
    chain: list[str] = []
    for model in [primary, *fallbacks]:
        if model and model not in chain:
            chain.append(model)
    return chain
