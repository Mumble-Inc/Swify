"""Parse tutor JSON from model text."""

from __future__ import annotations

import json
import re
from typing import Any

from app.ai.tutor.models import TutorTurnResult


def _extract_json_object(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    if not raw:
        return None
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL | re.IGNORECASE)
    if fence:
        raw = fence.group(1)
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def parse_tutor_turn(text: str) -> TutorTurnResult | None:
    data = _extract_json_object(text)
    if not data:
        return None

    response = str(data.get("response") or "").strip()
    if not response:
        return None

    needs_clarification = bool(data.get("needs_clarification"))
    goal_val = data.get("goal")
    goal = None if goal_val is None else str(goal_val).strip() or None
    scenario_val = data.get("scenario")
    scenario_id = None if scenario_val in (None, "", "null") else str(scenario_val).strip() or None

    if needs_clarification:
        goal = None
    elif goal is None:
        return None

    return TutorTurnResult(
        response=response,
        goal=goal,
        scenario_id=scenario_id,
        needs_clarification=needs_clarification,
    )
