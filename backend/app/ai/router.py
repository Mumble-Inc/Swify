"""Route tutoring scenarios by user goal."""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.grounding import TargetGrounding
from app.ai.protocols import GuidanceGenerator, ScreenUnderstanding, TaskPlanner, Verifier
from app.ai.scenarios.registry import resolve_scenario


@dataclass(frozen=True)
class AIBundle:
    scenario_id: str
    screen: ScreenUnderstanding
    planner: TaskPlanner
    grounding: TargetGrounding
    guidance: GuidanceGenerator
    verifier: Verifier


def bundle_for_goal(goal: str) -> AIBundle:
    scenario = resolve_scenario(goal)
    return AIBundle(
        scenario_id=scenario.id,
        screen=scenario.screen,
        planner=scenario.planner,
        grounding=scenario.grounding,
        guidance=scenario.guidance,
        verifier=scenario.verifier,
    )


def default_ai_bundle() -> AIBundle:
    return bundle_for_goal("")
