"""Turn a natural-language goal plus a live observation into a plan.

Two routes, chosen by what the goal actually asks for:

* **Deterministic** — browser navigation and web search. These are the highest-value
  flows and are fully specified by the observation, so no model call is involved. Fast
  and repeatable.
* **Model-assisted** — everything else. The model receives the goal and the *labels
  Accessibility actually reported*, and returns an ordered list of steps naming those
  labels. It never supplies coordinates and cannot name a control that is not on
  screen; grounding resolves each label to exact bounds.

When neither route can produce a plan, planning fails with a message the user can act
on. It does not fall back to a demo script.
"""

from __future__ import annotations

import logging
import re

from app.domain.observation import AxAvailability, Observation
from app.domain.plan import (
    Plan,
    PlannedStep,
    Region,
    VerificationKind,
    VerificationSpec,
)
from app.llm import client as llm
from app.llm.json_output import parse_json_object
from app.planning import browser
from app.planning.queries import named_control
from app.schemas.common import GuidanceAction

logger = logging.getLogger(__name__)


class PlanningError(Exception):
    """Raised when no plan can be produced. The message is user-facing."""


_SEARCH_VERBS = ("search", "google", "look up", "lookup", "find information", "find out")
_SITE_PATTERN = re.compile(
    r"(?:go\s+to|open|visit|navigate\s+to)\s+([a-z0-9][a-z0-9.-]*\.[a-z]{2,}(?:/\S*)?)",
    re.IGNORECASE,
)

#: Cap on steps offered to the model. A lesson longer than this is really several
#: lessons, and long model-authored plans drift from the user's actual goal.
MAX_MODEL_STEPS = 6
#: Labels sent to the model. Enough to describe a window, small enough to stay cheap.
MAX_LABELS = 60


def _looks_like_web_search(goal: str) -> bool:
    lowered = goal.lower()
    return any(verb in lowered for verb in _SEARCH_VERBS)


async def build_plan(goal: str, observation: Observation) -> Plan:
    """The plan for `goal` given what is on screen right now."""
    text = (goal or "").strip()
    if not text:
        raise PlanningError("Tell me what you'd like to do and I'll walk you through it.")

    if _looks_like_web_search(text):
        # Accessibility tells us which app is frontmost. When it cannot, the goal
        # itself is still enough to plan a web search; grounding then succeeds or
        # fails against whatever is actually on screen.
        if browser.is_browser(observation) or not observation.ax.usable:
            return browser.plan_web_search(text, observation)

    if browser.is_browser(observation):
        site = _SITE_PATTERN.search(text)
        if site:
            return browser.plan_open_site(text, site.group(1), observation)

    plan = await _plan_with_model(text, observation)
    if plan is not None:
        return plan

    raise PlanningError(_cannot_plan_message(observation))


def _cannot_plan_message(observation: Observation) -> str:
    """Explains what happened and what the user can change."""
    if observation.ax.availability == AxAvailability.PERMISSION_DENIED:
        return (
            "I need Accessibility access to see the app you want help with. "
            "Turn on Swify in System Settings → Privacy & Security → Accessibility."
        )
    if not observation.ax.usable:
        return (
            "I can't see the app you want help with. Bring it to the front, "
            "then ask me again."
        )
    app = observation.ax.app_name
    if not app:
        return (
            "I can't tell which app you want help with. "
            "Click its window, then ask me again."
        )
    return (
        f"I was looking at {app}, which isn't where I'd do that. "
        "Click the app you want help with, then ask me again."
    )


_PLAN_SYSTEM = """You plan step-by-step lessons for a tutor that teaches a person to \
use their own computer. The person performs every action; the tutor only points and \
explains.

You receive the person's goal and the list of controls currently visible on screen, \
each with an accessibility role and a label. Return a short plan.

Rules:
- Use only labels from the provided list, copied exactly. Never invent a control.
- One user action per step. Never combine two clicks into one step.
- Never include steps the tutor would perform itself; the person does everything.
- If the goal cannot be achieved with the visible controls, return {"steps": []}.

Reply with JSON only:
{"summary": "<short phrase>", "steps": [
  {"label": "<exact label>", "instruction": "<imperative, max 8 words>",
   "action": "click" | "type", "proves_done": "focused" | "typed"}
]}

"proves_done" must be "focused" for a click step and "typed" for a step where the \
person enters text."""


def _observed_labels(observation: Observation) -> list[dict[str, str]]:
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for element in observation.ax.elements:
        label = element.label.strip()
        if not label or not element.enabled:
            continue
        key = f"{element.role}|{label.lower()}"
        if key in seen:
            continue
        seen.add(key)
        out.append({"role": element.role, "label": label})
        if len(out) >= MAX_LABELS:
            break
    return out


async def _plan_with_model(goal: str, observation: Observation) -> Plan | None:
    labels = _observed_labels(observation)
    if not labels or not llm.available():
        return None

    listing = "\n".join(f"- {row['role']}: {row['label']}" for row in labels)
    prompt = (
        f"Goal: {goal}\n"
        f"Application: {observation.ax.app_name or 'unknown'}\n"
        f"Window: {observation.ax.window_title or 'untitled'}\n\n"
        f"Visible controls:\n{listing}"
    )

    result = await llm.complete(system=_PLAN_SYSTEM, prompt=prompt)
    if not result.ok:
        logger.info("model planning unavailable: %s", result.error)
        return None

    payload = parse_json_object(result.text)
    if not payload:
        logger.info("model planning returned unparseable output")
        return None

    known = {row["label"].lower(): row["label"] for row in labels}
    steps: list[PlannedStep] = []
    for raw in payload.get("steps", [])[:MAX_MODEL_STEPS]:
        if not isinstance(raw, dict):
            continue
        label = str(raw.get("label", "")).strip()
        # A label the model invented cannot be grounded, so the step is unusable.
        if label.lower() not in known:
            logger.info("dropping model step for unobserved label %r", label)
            continue
        instruction = str(raw.get("instruction", "")).strip()
        if not instruction:
            continue

        typed = str(raw.get("proves_done", "")).strip() == "typed"
        action = GuidanceAction.TYPE if typed else GuidanceAction.CLICK
        verify = (
            VerificationSpec(
                # The text is the user's own, so only its presence can be checked.
                kind=VerificationKind.FOCUS_VALUE_PRESENT,
                pending_hint=f"{instruction}.",
            )
            if typed
            else VerificationSpec(
                kind=VerificationKind.TARGET_FOCUSED,
                pending_hint=f"{instruction}.",
            )
        )
        steps.append(
            PlannedStep(
                id=f"model-step-{len(steps) + 1}",
                index=len(steps),
                title=instruction,
                instruction=instruction,
                action=action,
                target=named_control(known[label.lower()], region=Region.ANY),
                verify=verify,
            )
        )

    if not steps:
        return None

    return Plan(
        intent="model_authored",
        summary=str(payload.get("summary", "")).strip() or goal,
        steps=steps,
    )
