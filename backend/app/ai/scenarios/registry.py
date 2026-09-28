"""Scenario registry — route goals to tutoring implementations without hardcoding the engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from app.ai.deterministic.google_search import (
    GoogleSearchFallbackScreenUnderstanding,
    GoogleSearchGuidanceGenerator,
    GoogleSearchTaskPlanner,
    GoogleSearchVerifier,
)
from app.ai.grounding import SemanticTargetGrounding, TargetGrounding
from app.ai.vision import LayeredScreenUnderstanding, VisionScreenUnderstanding, VlmScreenUnderstanding
from app.ai.protocols import GuidanceGenerator, ScreenUnderstanding, TaskPlanner, Verifier
from app.ai.scenarios.generic import (
    GenericGuidanceGenerator,
    GenericScreenUnderstanding,
    GenericTaskPlanner,
    GenericVerifier,
)
from app.ai.scenarios.irctc import (
    IrctcGuidanceGenerator,
    IrctcScreenUnderstanding,
    IrctcTaskPlanner,
    IrctcVerifier,
)
from app.schemas.common import GuidanceAction


@dataclass(frozen=True)
class TutoringScenario:
    id: str
    name: str
    match: Callable[[str], bool]
    screen: ScreenUnderstanding
    planner: TaskPlanner
    grounding: TargetGrounding
    guidance: GuidanceGenerator
    verifier: Verifier


def _screen_stack(fallback: ScreenUnderstanding) -> ScreenUnderstanding:
    return LayeredScreenUnderstanding(
        VlmScreenUnderstanding(),
        VisionScreenUnderstanding(),
        fallback,
    )


def _google_bundle() -> TutoringScenario:
    return TutoringScenario(
        id="google_search",
        name="Google Search",
        match=lambda g: "google" in g.lower() and "search" in g.lower(),
        screen=_screen_stack(GoogleSearchFallbackScreenUnderstanding()),
        planner=GoogleSearchTaskPlanner(),
        grounding=SemanticTargetGrounding(default_action=GuidanceAction.CLICK),
        guidance=GoogleSearchGuidanceGenerator(),
        verifier=GoogleSearchVerifier(),
    )


def _irctc_bundle() -> TutoringScenario:
    return TutoringScenario(
        id="irctc_train_booking",
        name="IRCTC train booking",
        match=lambda g: "irctc" in g.lower() or (
            "train" in g.lower() and "book" in g.lower()
        ),
        screen=_screen_stack(IrctcScreenUnderstanding()),
        planner=IrctcTaskPlanner(),
        grounding=SemanticTargetGrounding(default_action=GuidanceAction.CLICK),
        guidance=IrctcGuidanceGenerator(),
        verifier=IrctcVerifier(),
    )


def _generic_bundle() -> TutoringScenario:
    return TutoringScenario(
        id="generic",
        name="Generic tutoring",
        match=lambda _g: True,
        screen=_screen_stack(GenericScreenUnderstanding()),
        planner=GenericTaskPlanner(),
        grounding=SemanticTargetGrounding(default_action=GuidanceAction.WAIT),
        guidance=GenericGuidanceGenerator(),
        verifier=GenericVerifier(),
    )


_SCENARIOS: list[TutoringScenario] = [
    _google_bundle(),
    _irctc_bundle(),
    _generic_bundle(),
]


def resolve_scenario(goal: str) -> TutoringScenario:
    for scenario in _SCENARIOS:
        if scenario.id != "generic" and scenario.match(goal):
            return scenario
    return _generic_bundle()


def scenario_for_id(scenario_id: str) -> TutoringScenario | None:
    needle = (scenario_id or "").strip()
    if not needle:
        return None
    for scenario in _SCENARIOS:
        if scenario.id == needle:
            return scenario
    return None


def scenario_id_for_goal(goal: str) -> str:
    return resolve_scenario(goal).id
