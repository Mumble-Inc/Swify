"""In-memory LLM settings for the local UI server (never persisted to disk)."""

from __future__ import annotations

import os
import re
import threading
from typing import Any

from config import load_config, redact_run_config
from llm.chain import DEFAULT_OPENROUTER_FALLBACK_MODELS
from state.models import RunConfig

_SECRET_PATTERNS = (
    re.compile(r"sk-or-[a-zA-Z0-9_-]+"),
    re.compile(r"Bearer\s+[^\s]+", re.IGNORECASE),
)


def sanitize_external_message(message: str) -> str:
    """Remove API key-like substrings from provider/user-facing error text."""
    text = message
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text


class RuntimeConfigStore:
    """Thread-safe runtime overrides; API key lives only in this process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._llm_provider_name: str | None = None
        self._openrouter_model: str | None = None
        self._openrouter_api_key: str | None = None
        self._openrouter_fallback_models: list[str] | None = None
        self._auto_fallback_enabled: bool | None = None
        self._max_concurrent_agents: int | None = None
        self._cursor_model: str | None = None

    def get_public(self) -> dict[str, Any]:
        base = load_config()
        with self._lock:
            provider = self._llm_provider_name or base.llm_provider_name
            model = self._openrouter_model or base.openrouter_model
            fallbacks = self._openrouter_fallback_models
            if fallbacks is None:
                fallbacks = (
                    base.openrouter_fallback_models
                    if base.openrouter_fallback_models
                    else list(DEFAULT_OPENROUTER_FALLBACK_MODELS)
                )
            auto_fallback = (
                self._auto_fallback_enabled
                if self._auto_fallback_enabled is not None
                else base.auto_fallback_enabled
            )
            key_configured = bool(
                (self._openrouter_api_key or "").strip()
                or (base.openrouter_api_key or "").strip()
            )
        with self._lock:
            cursor_model = self._cursor_model or "auto"
            max_concurrent = self._max_concurrent_agents or 3
        return {
            "llm_provider_name": provider,
            "openrouter_model": model,
            "cursor_model": cursor_model,
            "openrouter_fallback_models": fallbacks,
            "auto_fallback_enabled": auto_fallback,
            "max_concurrent_agents": max_concurrent,
            "openrouter_api_key_configured": key_configured,
            "cursor_api_key_configured": bool(os.environ.get("CURSOR_API_KEY", "").strip()),
            "runtime_key_in_memory": bool((self._openrouter_api_key or "").strip()),
        }

    def update(
        self,
        *,
        llm_provider_name: str | None = None,
        openrouter_model: str | None = None,
        openrouter_api_key: str | None = None,
        openrouter_fallback_models: list[str] | None = None,
        auto_fallback_enabled: bool | None = None,
        max_concurrent_agents: int | None = None,
        cursor_model: str | None = None,
        clear_api_key: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            if llm_provider_name is not None:
                self._llm_provider_name = llm_provider_name.strip().lower() or None
            if openrouter_model is not None:
                self._openrouter_model = openrouter_model.strip() or None
            if openrouter_fallback_models is not None:
                self._openrouter_fallback_models = [
                    m.strip() for m in openrouter_fallback_models if m.strip()
                ]
            if auto_fallback_enabled is not None:
                self._auto_fallback_enabled = auto_fallback_enabled
            if max_concurrent_agents is not None:
                self._max_concurrent_agents = max(1, min(8, max_concurrent_agents))
            if cursor_model is not None:
                self._cursor_model = cursor_model.strip() or None
            if clear_api_key:
                self._openrouter_api_key = None
            elif openrouter_api_key is not None:
                stripped = openrouter_api_key.strip()
                self._openrouter_api_key = stripped or None
        return self.get_public()

    def apply_to_run_config(self, config: RunConfig) -> RunConfig:
        base = load_config()
        public = self.get_public()
        with self._lock:
            provider = self._llm_provider_name or config.llm_provider_name or base.llm_provider_name
            model = self._openrouter_model or config.openrouter_model or base.openrouter_model
            runtime_key = (self._openrouter_api_key or "").strip()
            env_key = (base.openrouter_api_key or "").strip()
            api_key = runtime_key or env_key
        return config.model_copy(
            update={
                "llm_provider_name": provider,
                "openrouter_model": model,
                "openrouter_api_key": api_key,
                "openrouter_fallback_models": public["openrouter_fallback_models"],
                "auto_fallback_enabled": public["auto_fallback_enabled"],
            }
        )

    def openrouter_credentials(self) -> tuple[str, str]:
        base = load_config()
        with self._lock:
            api_key = (self._openrouter_api_key or "").strip() or (
                base.openrouter_api_key or ""
            ).strip()
            model = (self._openrouter_model or base.openrouter_model or "").strip()
        return api_key, model

    def openrouter_model_chain(self) -> list[str]:
        from llm.chain import build_openrouter_model_chain

        base = load_config()
        with self._lock:
            runtime_key = (self._openrouter_api_key or "").strip()
            env_key = (base.openrouter_api_key or "").strip()
            api_key = runtime_key or env_key
        cfg = self.apply_to_run_config(
            RunConfig(repo_root=base.repo_root, openrouter_api_key=api_key)
        )
        return build_openrouter_model_chain(cfg)

    def reset_for_tests(self) -> None:
        with self._lock:
            self._llm_provider_name = None
            self._openrouter_model = None
            self._openrouter_api_key = None
            self._openrouter_fallback_models = None
            self._auto_fallback_enabled = None


RUNTIME = RuntimeConfigStore()
