"""Load orchestrator configuration from environment."""

from __future__ import annotations

import json
import os
from pathlib import Path

from state.models import RunConfig

_ORCHESTRATOR_DIR = Path(__file__).resolve().parent
_DEFAULT_REPO_ROOT = _ORCHESTRATOR_DIR.parent


def _parse_verify_commands(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    stripped = raw.strip()
    if stripped.startswith("["):
        parsed = json.loads(stripped)
        if not isinstance(parsed, list):
            raise ValueError("ORCHESTRATOR_VERIFY_COMMANDS JSON must be a list of strings")
        return [str(item) for item in parsed]
    return [line.strip() for line in stripped.splitlines() if line.strip()]


def load_config() -> RunConfig:
    repo_raw = os.environ.get("SWIFY_REPO_ROOT")
    repo_root = Path(repo_raw).resolve() if repo_raw else _DEFAULT_REPO_ROOT.resolve()

    provider = os.environ.get("ORCHESTRATOR_LLM_PROVIDER", "stub").strip().lower()
    max_attempts = int(os.environ.get("ORCHESTRATOR_MAX_TASK_ATTEMPTS", "3"))

    return RunConfig(
        repo_root=repo_root,
        max_attempts=max_attempts,
        verify_commands=_parse_verify_commands(os.environ.get("ORCHESTRATOR_VERIFY_COMMANDS")),
        llm_provider_name=provider,
        ollama_base_url=os.environ.get(
            "ORCHESTRATOR_OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        ).rstrip("/"),
        ollama_model=os.environ.get("ORCHESTRATOR_OLLAMA_MODEL", "").strip(),
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=os.environ.get(
            "ORCHESTRATOR_OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"
        ).strip(),
        openrouter_fallback_models=_parse_fallback_models(
            os.environ.get("ORCHESTRATOR_OPENROUTER_FALLBACK_MODELS")
        ),
        auto_fallback_enabled=os.environ.get(
            "ORCHESTRATOR_AUTO_FALLBACK", "true"
        ).strip().lower()
        not in {"0", "false", "no"},
    )


def _parse_fallback_models(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    stripped = raw.strip()
    if stripped.startswith("["):
        parsed = json.loads(stripped)
        if not isinstance(parsed, list):
            raise ValueError("ORCHESTRATOR_OPENROUTER_FALLBACK_MODELS must be a JSON list")
        return [str(item).strip() for item in parsed if str(item).strip()]
    return [part.strip() for part in stripped.split(",") if part.strip()]


def redact_run_config(config: RunConfig) -> RunConfig:
    """Strip secrets before persisting run state or run records."""
    if not (config.openrouter_api_key or "").strip():
        return config
    return config.model_copy(update={"openrouter_api_key": ""})
