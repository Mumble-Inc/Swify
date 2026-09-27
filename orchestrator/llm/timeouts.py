"""HTTP timeouts for OpenRouter (bounded model attempts)."""

from __future__ import annotations

import httpx

OPENROUTER_TIMEOUT = httpx.Timeout(
    connect=10.0,
    read=45.0,
    write=10.0,
    pool=10.0,
)

TRANSIENT_BACKOFF_SECONDS = 0.5
