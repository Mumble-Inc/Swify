"""Structured conversational tutor output."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TutorTurnResult(BaseModel):
    """Normalized tutoring intent from natural language."""

    response: str = Field(description="Short conversational acknowledgement for the user.")
    goal: str | None = Field(
        default=None,
        description="Normalized goal for the task engine; null when clarification is needed.",
    )
    scenario_id: str | None = Field(
        default=None,
        description="Optional scenario hint when routing is confident.",
    )
    needs_clarification: bool = False

    @property
    def ready_for_task(self) -> bool:
        return not self.needs_clarification and bool((self.goal or "").strip())
