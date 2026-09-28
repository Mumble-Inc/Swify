"""In-process request limits.

Counters live in this process only. They are not a shared store, and they are not
per-account quotas: the tutoring API has no user accounts.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque

from app.config import Settings

logger = logging.getLogger(__name__)

_DAY_SECONDS = 86_400


class RateGate:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._windows: dict[str, deque[float]] = defaultdict(deque)

    def client_ip(self, scope: dict) -> str:
        if self._settings.trust_proxy:
            for name, value in scope.get("headers") or []:
                if name.lower() == b"x-forwarded-for":
                    first = value.decode("latin-1").split(",")[0].strip()
                    if first:
                        return first
        client = scope.get("client")
        if client and client[0]:
            return str(client[0])
        return "unknown"

    def allow_http(self, method: str, path: str, ip: str) -> bool:
        rule = _http_rule(method, path)
        if rule is None:
            return True
        cap = getattr(self._settings, rule)
        if not self._hit(f"{rule}:{ip}", cap, 60.0):
            logger.info("rate_limited path=%s method=%s", path, method)
            return False
        if method == "POST" and path.rstrip("/") == "/api/v1/lessons":
            if not self._hit(
                f"lesson-day:{ip}",
                self._settings.lessons_per_ip_per_day,
                _DAY_SECONDS,
            ):
                logger.info("lesson_quota path=%s", path)
                return False
        return True

    @property
    def max_body_bytes(self) -> int:
        return self._settings.max_http_body_bytes

    def allow_ws(self, ip: str) -> bool:
        ok = self._hit(
            f"rate_ws_per_minute:{ip}",
            self._settings.rate_ws_per_minute,
            60.0,
        )
        if not ok:
            logger.info("rate_limited path=/ws")
        return ok

    def _hit(self, key: str, limit: int, window: float) -> bool:
        if limit < 1:
            return False
        now = time.monotonic()
        bucket = self._windows[key]
        cutoff = now - window
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def _http_rule(method: str, path: str) -> str | None:
    normalized = path.rstrip("/") or "/"
    if normalized == "/health":
        return "rate_read_per_minute"
    if normalized == "/api/v1/sessions" and method == "POST":
        return "rate_session_per_minute"
    if normalized == "/api/v1/lessons" and method == "POST":
        return "rate_lesson_per_minute"
    if normalized.startswith("/api/"):
        return "rate_read_per_minute"
    return None
