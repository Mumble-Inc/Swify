"""AI component interfaces — swap stubs for real models without changing the API layer."""

from __future__ import annotations

from typing import Any, Protocol

from app.schemas.common import (
    GroundedTarget,
    GuidanceInstruction,
    TaskStep,
    VerificationRequest,
    VerificationResult,
)


class ScreenUnderstanding(Protocol):
    async def analyze_frame(self, image_ref: str, context: dict[str, Any]) -> dict[str, Any]:
        """Return structured UI hypotheses (regions, labels, confidence)."""


class TaskPlanner(Protocol):
    async def plan_steps(self, goal: str, **kwargs: Any) -> list[TaskStep]:
        """Break a user goal into ordered tutoring steps."""


class TargetGrounding(Protocol):
    async def ground_target(
        self,
        step: TaskStep,
        understanding: dict[str, Any] | None,
    ) -> GroundedTarget:
        """Map screen understanding to a concrete overlay target."""


class GuidanceGenerator(Protocol):
    async def generate_guidance(
        self,
        step: TaskStep,
        understanding: dict[str, Any] | None,
        grounded: GroundedTarget | None = None,
    ) -> GuidanceInstruction:
        """Produce overlay-ready guidance for the active step."""


class Verifier(Protocol):
    async def verify(
        self,
        request: VerificationRequest,
        understanding: dict[str, Any] | None,
    ) -> VerificationResult:
        """Check whether the user completed the expected outcome for a step."""
