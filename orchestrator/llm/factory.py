"""Construct LLM providers from run configuration."""

from __future__ import annotations

from llm.errors import LLMUsageTrace
from llm.ollama import OllamaProvider
from llm.openrouter import OpenRouterProvider
from llm.protocol import LLMProvider
from llm.resilient import ResilientLLMProvider
from llm.stub import StubLLMProvider
from llm.timeouts import OPENROUTER_TIMEOUT
from state.models import RunConfig

if False:  # TYPE_CHECKING without import cycle
    from events import EventSink


def create_llm_provider(
    config: RunConfig,
    *,
    event_sink: object | None = None,
    run_id: str | None = None,
    usage_trace: LLMUsageTrace | None = None,
) -> LLMProvider:
    name = config.llm_provider_name.lower()
    if name == "stub":
        return StubLLMProvider()
    if name == "ollama":
        model = (config.ollama_model or "").strip()
        if not model:
            raise ValueError(
                "ORCHESTRATOR_OLLAMA_MODEL is required when ORCHESTRATOR_LLM_PROVIDER=ollama."
            )
        return OllamaProvider(
            base_url=config.ollama_base_url,
            model=model,
        )
    if name == "openrouter":
        api_key = (config.openrouter_api_key or "").strip()
        if not api_key:
            raise ValueError(
                "OPENROUTER_API_KEY is required when ORCHESTRATOR_LLM_PROVIDER=openrouter."
            )
        model = (config.openrouter_model or "").strip()
        if not model:
            raise ValueError(
                "ORCHESTRATOR_OPENROUTER_MODEL must not be empty when using openrouter."
            )
        trace = usage_trace or LLMUsageTrace()
        trace.selected_model = model
        return ResilientLLMProvider(
            config,
            event_sink=event_sink,  # type: ignore[arg-type]
            run_id=run_id,
            usage_trace=trace,
        )
    raise ValueError(
        f"Unknown ORCHESTRATOR_LLM_PROVIDER: {config.llm_provider_name}. "
        "Use 'stub', 'ollama', or 'openrouter'."
    )


def create_openrouter_provider_for_test(api_key: str, model: str) -> OpenRouterProvider:
    """Direct OpenRouter client (no fallback) for connection tests."""
    return OpenRouterProvider(api_key=api_key, model=model, timeout=OPENROUTER_TIMEOUT)
