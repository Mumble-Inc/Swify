"""Runtime-only model health (process memory, never persisted)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field


@dataclass
class ModelHealth:
    success_count: int = 0
    failure_count: int = 0
    last_failure_reason: str | None = None
    last_failure_at: float | None = None
    total_latency_seconds: float = 0.0
    latency_samples: int = 0
    cooldown_until: float = 0.0

    @property
    def average_latency(self) -> float | None:
        if self.latency_samples == 0:
            return None
        return self.total_latency_seconds / self.latency_samples


class ModelHealthStore:
    """Thread-safe in-memory health; cools down repeat failures temporarily."""

    def __init__(self, *, failure_threshold: int = 3, cooldown_seconds: float = 120.0) -> None:
        self._lock = threading.Lock()
        self._models: dict[str, ModelHealth] = {}
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds

    def record_success(self, model: str, latency_seconds: float) -> None:
        with self._lock:
            health = self._models.setdefault(model, ModelHealth())
            health.success_count += 1
            health.total_latency_seconds += latency_seconds
            health.latency_samples += 1

    def record_failure(self, model: str, reason: str) -> None:
        with self._lock:
            health = self._models.setdefault(model, ModelHealth())
            health.failure_count += 1
            health.last_failure_reason = reason[:500]
            health.last_failure_at = time.time()
            if health.failure_count >= self._failure_threshold:
                health.cooldown_until = time.time() + self._cooldown_seconds

    def is_on_cooldown(self, model: str) -> bool:
        with self._lock:
            health = self._models.get(model)
            if not health:
                return False
            if health.cooldown_until and time.time() < health.cooldown_until:
                return True
            if health.cooldown_until and time.time() >= health.cooldown_until:
                health.cooldown_until = 0.0
                health.failure_count = 0
            return False

    def deprioritize(self, models: list[str]) -> list[str]:
        """Move cooled-down models to the end without removing them."""
        active = [m for m in models if not self.is_on_cooldown(m)]
        cooled = [m for m in models if self.is_on_cooldown(m)]
        return active + cooled

    def snapshot(self, model: str) -> dict[str, object]:
        with self._lock:
            health = self._models.get(model)
            if not health:
                return {}
            return {
                "success_count": health.success_count,
                "failure_count": health.failure_count,
                "last_failure_reason": health.last_failure_reason,
                "average_latency": health.average_latency,
                "on_cooldown": self.is_on_cooldown(model),
            }

    def reset_for_tests(self) -> None:
        with self._lock:
            self._models.clear()


MODEL_HEALTH = ModelHealthStore()
