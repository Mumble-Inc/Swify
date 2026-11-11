"""Reject invalid plans before they reach the lifecycle."""

from __future__ import annotations

import re

from app.domain.plan import Plan, VerificationKind
from app.planning.errors import PlanningError

_COORD = re.compile(r"\b(x|y)\s*=\s*\d+", re.IGNORECASE)


def validate_plan(plan: Plan) -> None:
    if plan.goal_already_satisfied:
        return
    if not plan.steps:
        raise PlanningError("I couldn't break that into steps.")
    if len(plan.steps) > 24:
        raise PlanningError("That goal is too large for one lesson. Try a smaller part.")

    for step in plan.steps:
        blob = f"{step.id} {step.instruction} {step.title}"
        if _COORD.search(blob):
            raise PlanningError("Internal plan error.")
        if step.verify.kind == VerificationKind.REQUESTED_VALUE and not step.verify.expected_value:
            raise PlanningError("Internal plan error.")
        if step.verify.kind == VerificationKind.FOCUS_VALUE_PRESENT and step.verify.expected_value:
            raise PlanningError("Internal plan error.")
