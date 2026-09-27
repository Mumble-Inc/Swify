"""Central resilient LLM router with model fallback and bounded retries."""

from __future__ import annotations

import time
from typing import Any, Callable, TypeVar

from pydantic import BaseModel

from events import EventSink, publish_event
from llm.chain import build_openrouter_model_chain
from llm.errors import (
    LLMAllModelsFailedError,
    LLMConnectionError,
    LLMEmptyResponseError,
    LLMError,
    LLMHTTPError,
    LLMInvalidJSONError,
    LLMProviderError,
    LLMSchemaValidationError,
    LLMTimeoutError,
    LLMAttemptRecord,
    LLMUsageTrace,
)
from llm.health import MODEL_HEALTH
from llm.openrouter import OpenRouterProvider
from llm.protocol import Message
from llm.timeouts import TRANSIENT_BACKOFF_SECONDS
from state.models import RunConfig
from ui.runtime_config import sanitize_external_message

T = TypeVar("T", bound=BaseModel)

_CORRECTIVE = (
    "Your previous response was invalid. Return ONLY a single JSON object that "
    "matches the required schema. No markdown, no commentary."
)


def classify_llm_error(exc: BaseException, *, model: str) -> LLMError:
    if isinstance(exc, LLMError):
        return exc
    import httpx

    if isinstance(exc, httpx.TimeoutException):
        return LLMTimeoutError(sanitize_external_message(str(exc)), model=model)
    if isinstance(exc, httpx.ConnectError):
        return LLMConnectionError(sanitize_external_message(str(exc)), model=model)
    message = sanitize_external_message(str(exc))
    lowered = message.lower()
    if "timed out" in lowered or "timeout" in lowered:
        return LLMTimeoutError(message, model=model)
    if "network" in lowered or "connection" in lowered:
        return LLMConnectionError(message, model=model)
    if "empty" in lowered:
        return LLMEmptyResponseError(message, model=model)
    if "non-json" in lowered or "json" in lowered:
        return LLMInvalidJSONError(message, model=model)
    if "schema" in lowered or "validation" in lowered:
        return LLMSchemaValidationError(message, model=model)
    return LLMProviderError(message, model=model)


def _is_transient(err: LLMError) -> bool:
    if isinstance(err, (LLMTimeoutError, LLMConnectionError)):
        return True
    if isinstance(err, LLMHTTPError):
        return err.status_code in {408, 429} or err.status_code >= 500
    return False


def _is_bad_output(err: LLMError) -> bool:
    return isinstance(
        err,
        (LLMEmptyResponseError, LLMInvalidJSONError, LLMSchemaValidationError),
    )


def _is_config_error(err: LLMError) -> bool:
    if isinstance(err, LLMHTTPError):
        return err.status_code in {400, 401, 402}
    return False


class ResilientLLMProvider:
    """OpenRouter-only router: fallback chain, retries, events, health."""

    def __init__(
        self,
        config: RunConfig,
        *,
        event_sink: EventSink | None = None,
        run_id: str | None = None,
        usage_trace: LLMUsageTrace | None = None,
    ) -> None:
        api_key = (config.openrouter_api_key or "").strip()
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY is required when using openrouter.")
        self._api_key = api_key
        self._config = config
        self._event_sink = event_sink
        self._run_id = run_id
        self._usage = usage_trace or LLMUsageTrace()
        chain = build_openrouter_model_chain(config)
        if config.auto_fallback_enabled:
            self._models = MODEL_HEALTH.deprioritize(chain)
        else:
            self._models = chain[:1] if chain else []
        if self._models:
            self._usage.selected_model = self._models[0]

    @property
    def usage_trace(self) -> LLMUsageTrace:
        return self._usage

    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> BaseModel:
        role_name = role or "unknown"

        def call(provider: OpenRouterProvider, msgs: list[Message]) -> BaseModel:
            return provider.complete_structured(msgs, schema, temperature=temperature, role=role)

        return self._execute_with_fallback(role_name, call, list(messages), schema)

    def complete_text(
        self,
        messages: list[Message],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> str:
        role_name = role or "unknown"

        def call(provider: OpenRouterProvider, msgs: list[Message]) -> str:
            return provider.complete_text(msgs, temperature=temperature, role=role)

        return self._execute_with_fallback(role_name, call, list(messages), None)

    def _execute_with_fallback(
        self,
        role: str,
        operation: Callable[[OpenRouterProvider, list[Message]], Any],
        messages: list[Message],
        schema: type[BaseModel] | None,
    ) -> Any:
        if not self._models:
            raise LLMAllModelsFailedError(
                "No OpenRouter models configured.",
                role=role,
                attempts=[],
            )

        attempt_log: list[dict[str, Any]] = []
        global_attempt = 0

        for index, model in enumerate(self._models):
            if index > 0:
                publish_event(
                    self._event_sink,
                    "llm_fallback_started",
                    f"Falling back to: {model}",
                    run_id=self._run_id,
                    data={"role": role, "model": model, "attempt": global_attempt + 1},
                )

            provider = OpenRouterProvider(api_key=self._api_key, model=model)
            msgs = list(messages)
            retries_left = 1

            while True:
                global_attempt += 1
                publish_event(
                    self._event_sink,
                    "llm_attempt_started",
                    f"Trying model: {model}",
                    run_id=self._run_id,
                    data={"role": role, "model": model, "attempt": global_attempt},
                )
                started = time.perf_counter()
                try:
                    result = operation(provider, msgs)
                except Exception as exc:  # noqa: BLE001
                    latency = time.perf_counter() - started
                    err = classify_llm_error(exc, model=model)
                    MODEL_HEALTH.record_failure(model, err.failure_type)
                    record = LLMAttemptRecord(
                        role=role,
                        model=model,
                        attempt=global_attempt,
                        latency_seconds=latency,
                        failure_type=err.failure_type,
                        message=err.sanitized_message(),
                        success=False,
                    )
                    self._usage.add(record)
                    attempt_log.append(record.to_dict())
                    publish_event(
                        self._event_sink,
                        "llm_attempt_failed",
                        f"{model} — {err.failure_type}: {err.sanitized_message()}",
                        run_id=self._run_id,
                        data={
                            "role": role,
                            "model": model,
                            "attempt": global_attempt,
                            "latency_seconds": round(latency, 3),
                            "failure_type": err.failure_type,
                        },
                    )

                    if _is_config_error(err):
                        break

                    if retries_left > 0 and (_is_transient(err) or _is_bad_output(err)):
                        retries_left -= 1
                        time.sleep(TRANSIENT_BACKOFF_SECONDS)
                        if _is_bad_output(err) and schema is not None:
                            msgs = msgs + [
                                Message(role="user", content=_CORRECTIVE),
                            ]
                        continue
                    break

                latency = time.perf_counter() - started
                MODEL_HEALTH.record_success(model, latency)
                record = LLMAttemptRecord(
                    role=role,
                    model=model,
                    attempt=global_attempt,
                    latency_seconds=latency,
                    success=True,
                )
                self._usage.add(record)
                publish_event(
                    self._event_sink,
                    "llm_attempt_succeeded",
                    f"{model} succeeded in {latency:.1f}s",
                    run_id=self._run_id,
                    data={
                        "role": role,
                        "model": model,
                        "attempt": global_attempt,
                        "latency_seconds": round(latency, 3),
                    },
                )
                return result

        publish_event(
            self._event_sink,
            "llm_all_models_failed",
            "All configured models failed for this request.",
            run_id=self._run_id,
            data={"role": role, "attempts": attempt_log},
        )
        summary = _format_aggregate_failure(role, attempt_log)
        raise LLMAllModelsFailedError(summary, role=role, attempts=attempt_log)


def _format_aggregate_failure(role: str, attempts: list[dict[str, Any]]) -> str:
    if not attempts:
        return f"All models failed for role={role}."
    lines = [f"All models failed for role={role}:"]
    for item in attempts:
        latency = item.get("latency_seconds")
        lat = f"{latency:.1f}s" if isinstance(latency, (int, float)) else "?"
        lines.append(
            f"  - {item.get('model')}: {item.get('failure_type')} ({lat}) — {item.get('message', '')}"
        )
    lines.append("Check Settings primary/fallback models and API key, or use Test all models.")
    return "\n".join(lines)
