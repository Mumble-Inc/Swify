"""VLM attempt tracing for resilient OpenRouter provider."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class VlmAttempt:
    model: str
    outcome: str
    http_status: int | None = None
    reason: str = ""
    next_model: str | None = None


@dataclass
class VlmAttemptLog:
    attempts: list[VlmAttempt] = field(default_factory=list)
    success_model: str | None = None

    def format_lines(self) -> list[str]:
        lines: list[str] = []
        for attempt in self.attempts:
            lines.append(f"[vlm] trying {attempt.model}")
            if attempt.outcome == "success":
                lines.append(f"[vlm] success ({attempt.model})")
            elif attempt.http_status == 429:
                lines.append("[vlm] 429 rate limited")
            elif attempt.http_status == 402:
                lines.append("[vlm] 402 payment required (skipping to next free model)")
            elif attempt.http_status in {403, 404}:
                lines.append(f"[vlm] {attempt.http_status} unavailable")
            elif attempt.http_status and attempt.http_status >= 500:
                lines.append(f"[vlm] {attempt.http_status} server error")
            elif attempt.reason:
                lines.append(f"[vlm] failed: {attempt.reason}")
            if attempt.next_model:
                lines.append(f"[vlm] next model: {attempt.next_model}")
        if not self.success_model and self.attempts:
            lines.append("[vlm] all free model candidates failed")
        return lines
