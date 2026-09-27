"""Scenario registry — route goals to tutoring implementations without hardcoding the engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from app.ai.deterministic.google_search import (
    GoogleSearchGuidanceGenerator,
    GoogleSearchScreenUnderstanding,
    GoogleSearchTaskPlanner,
    GoogleSearchVerifier,
)
from app.ai.grounding import PassthroughGrounding, TargetGrounding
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


def _google_bundle() -> TutoringScenario:
    return TutoringScenario(
        id="google_search",
        name="Google Search",
        match=lambda g: "google" in g.lower() and "search" in g.lower(),
        screen=GoogleSearchScreenUnderstanding(),
        planner=GoogleSearchTaskPlanner(),
        grounding=PassthroughGrounding(default_action=GuidanceAction.CLICK),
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
        screen=IrctcScreenUnderstanding(),
        planner=IrctcTaskPlanner(),
        grounding=PassthroughGrounding(default_action=GuidanceAction.CLICK),
        guidance=IrctcGuidanceGenerator(),
        verifier=IrctcVerifier(),
    )


def _generic_bundle() -> TutoringScenario:
    return TutoringScenario(
        id="generic",
        name="Generic tutoring",
        match=lambda _g: True,
        screen=GenericScreenUnderstanding(),
        planner=GenericTaskPlanner(),
        grounding=PassthroughGrounding(default_action=GuidanceAction.WAIT),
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


def scenario_id_for_goal(goal: str) -> str:
    return resolve_scenario(goal).id
