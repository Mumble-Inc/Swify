"""OpenRouter VLM HTTP errors (surfaced in strict/debug mode)."""

from __future__ import annotations


class OpenRouterVlmHttpError(Exception):
    def __init__(
        self,
        *,
        status_code: int,
        model: str,
        message: str,
        response_body: str = "",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.model = model
        self.response_body = response_body


class OpenRouterVlmExhaustedError(Exception):
    """All free OpenRouter VLM candidates failed (strict harness mode)."""

    def __init__(self, message: str, *, attempts: list | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.attempts = attempts or []


def format_openrouter_http_error(status_code: int, model: str, response_body: str) -> str:
    body_snip = (response_body or "").strip()[:300]
    causes = {
        402: "Payment required — this model is not free or your account has no credits.",
        403: "Forbidden — API key invalid or model access denied.",
        429: "Rate limited — too many requests; retry later.",
    }
    cause = causes.get(status_code, "OpenRouter rejected the VLM request.")
    return (
        f"OpenRouter HTTP {status_code} for model '{model}'. {cause} "
        f"The harness did not receive a valid VLM response. "
        f"Response snippet: {body_snip or '(empty)'}"
    )
