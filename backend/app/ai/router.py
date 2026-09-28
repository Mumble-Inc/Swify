"""Route tutoring scenarios by user goal."""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.grounding import TargetGrounding
from app.ai.protocols import GuidanceGenerator, ScreenUnderstanding, TaskPlanner, Verifier
from app.ai.scenarios.registry import TutoringScenario, resolve_scenario, scenario_for_id
from app.schemas.common import TaskState


@dataclass(frozen=True)
class AIBundle:
    scenario_id: str
    screen: ScreenUnderstanding
    planner: TaskPlanner
    grounding: TargetGrounding
    guidance: GuidanceGenerator
    verifier: Verifier


def _bundle_from_scenario(scenario: TutoringScenario) -> AIBundle:
    return AIBundle(
        scenario_id=scenario.id,
        screen=scenario.screen,
        planner=scenario.planner,
        grounding=scenario.grounding,
        guidance=scenario.guidance,
        verifier=scenario.verifier,
    )


def bundle_for_goal(goal: str) -> AIBundle:
    return _bundle_from_scenario(resolve_scenario(goal))


def bundle_for_task(state: TaskState) -> AIBundle:
    """Prefer persisted scenario_id (e.g. tutor hint) over goal substring routing."""
    if state.scenario_id:
        hinted = scenario_for_id(state.scenario_id)
        if hinted is not None:
            return _bundle_from_scenario(hinted)
    return bundle_for_goal(state.goal)


def default_ai_bundle() -> AIBundle:
    return bundle_for_goal("")
