"""Route AI protocol implementations by tutoring scenario."""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.deterministic.google_search import (
    GoogleSearchGuidanceGenerator,
    GoogleSearchScreenUnderstanding,
    GoogleSearchTaskPlanner,
    GoogleSearchVerifier,
)
from app.ai.protocols import GuidanceGenerator, ScreenUnderstanding, TaskPlanner, Verifier
from app.ai.scenarios import is_google_search_demo
from app.ai.stubs import StubGuidanceGenerator, StubScreenUnderstanding, StubTaskPlanner, StubVerifier


@dataclass(frozen=True)
class AIBundle:
    screen: ScreenUnderstanding
    planner: TaskPlanner
    guidance: GuidanceGenerator
    verifier: Verifier


def bundle_for_goal(goal: str) -> AIBundle:
    if is_google_search_demo(goal):
        return AIBundle(
            screen=GoogleSearchScreenUnderstanding(),
            planner=GoogleSearchTaskPlanner(),
            guidance=GoogleSearchGuidanceGenerator(),
            verifier=GoogleSearchVerifier(),
        )
    return AIBundle(
        screen=StubScreenUnderstanding(),
        planner=StubTaskPlanner(),
        guidance=StubGuidanceGenerator(),
        verifier=StubVerifier(),
    )


def default_ai_bundle() -> AIBundle:
    """Default when no goal is available (tests); uses generic stubs."""
    return bundle_for_goal("")
