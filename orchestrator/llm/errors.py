"""Structured LLM failure types for routing, UI, and tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class LLMError(Exception):
    """Base class for LLM failures."""

    failure_type: str = "provider_error"

    def __init__(self, message: str, *, model: str | None = None) -> None:
        super().__init__(message)
        self.model = model
        self.message = message

    def sanitized_message(self) -> str:
        return self.message


class LLMTimeoutError(LLMError):
    failure_type = "timeout"


class LLMConnectionError(LLMError):
    failure_type = "connection_error"


class LLMHTTPError(LLMError):
    failure_type = "http_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        model: str | None = None,
    ) -> None:
        super().__init__(message, model=model)
        self.status_code = status_code


class LLMEmptyResponseError(LLMError):
    failure_type = "empty_response"


class LLMInvalidJSONError(LLMError):
    failure_type = "invalid_json"


class LLMSchemaValidationError(LLMError):
    failure_type = "schema_validation"


class LLMProviderError(LLMError):
    failure_type = "provider_error"


class LLMAllModelsFailedError(LLMError):
    failure_type = "all_models_failed"

    def __init__(
        self,
        message: str,
        *,
        role: str,
        attempts: list[dict[str, Any]],
    ) -> None:
        super().__init__(message)
        self.role = role
        self.attempts = attempts


@dataclass
class LLMAttemptRecord:
    role: str
    model: str
    attempt: int
    latency_seconds: float | None = None
    failure_type: str | None = None
    message: str | None = None
    success: bool = False

    def to_dict(self) -> dict[str, Any]:
        from ui.runtime_config import sanitize_external_message

        message = self.message
        if message:
            message = sanitize_external_message(message)
        return {
            "role": self.role,
            "model": self.model,
            "attempt": self.attempt,
            "latency_seconds": self.latency_seconds,
            "failure_type": self.failure_type,
            "message": message,
            "success": self.success,
        }


@dataclass
class LLMUsageTrace:
    """Accumulated LLM routing data for a run (no secrets)."""

    selected_model: str | None = None
    successful_model: str | None = None
    attempts: list[LLMAttemptRecord] = field(default_factory=list)

    def add(self, record: LLMAttemptRecord) -> None:
        self.attempts.append(record)
        if record.success and record.model:
            self.successful_model = record.model

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_model": self.selected_model,
            "successful_model": self.successful_model,
            "attempted_models": [a.model for a in self.attempts],
            "attempts": [a.to_dict() for a in self.attempts],
        }
