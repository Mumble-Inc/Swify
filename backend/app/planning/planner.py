"""Goal-driven planning: understand → compose → validate, with model fallback."""

from __future__ import annotations

import logging

from app.domain.goal import GoalIntent, ParsedGoal
from app.domain.observation import AxAvailability, Observation
from app.domain.plan import (
    Plan,
    PlannedStep,
    Region,
    ValueMatchMode,
    VerificationKind,
    VerificationSpec,
)
from app.llm import client as llm
from app.llm.json_output import parse_json_object
from app.planning.compose import compose_plan
from app.planning import browser
from app.planning.context import (
    browser_supports_task,
    is_browser_context_task,
    refine_goal_for_observation,
)
from app.planning.errors import PlanningError  # noqa: F401 — re-exported for callers
from app.planning.queries import named_control
from app.planning.understand import understand_goal
from app.planning.validate import validate_plan
from app.schemas.common import GuidanceAction

logger = logging.getLogger(__name__)

MAX_MODEL_STEPS = 8
MAX_LABELS = 60


async def build_plan(goal: str, observation: Observation) -> Plan:
    text = (goal or "").strip()
    if not text:
        raise PlanningError("Tell me what you'd like to do and I'll walk you through it.")

    parsed = refine_goal_for_observation(text, observation)

    if is_browser_context_task(parsed):
        if not browser_supports_task(parsed, observation):
            raise PlanningError(_browser_task_context_message(parsed, observation))
        plan = compose_plan(parsed, observation)
        validate_plan(plan)
        return plan

    plan = await _plan_with_model(text, observation)
    if plan is not None:
        validate_plan(plan)
        return plan

    raise PlanningError(_cannot_plan_message(observation))


def _browser_task_context_message(parsed: ParsedGoal, observation: Observation) -> str:
    if browser.is_browser(observation):
        host = parsed.destination_host or parsed.site or "the requested site"
        return (
            f"I can see the browser, but I can't confirm you're on {host} yet. "
            "Make sure the booking page is fully loaded, then try again."
        )
    return _cannot_plan_message(observation)


def _cannot_plan_message(observation: Observation) -> str:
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
    if browser.is_browser(observation):
        return (
            "I need a clearer goal for this browser page. "
            "For example: book a train from Chennai to Bangalore on IRCTC."
        )
    app = observation.ax.app_name or (observation.focus.app_name if observation.focus else "")
    if not app:
        return (
            "I can't tell which app you want help with. "
            "Click its window, then ask me again."
        )
    return (
        f"I can't plan that task in {app}. "
        "Bring the app you want help with to the front and try again."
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
   "action": "click" | "type", "proves_done": "focused" | "typed",
   "expected_text": "<when proves_done is typed and a specific value is required>"}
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
        if label.lower() not in known:
            logger.info("dropping model step for unobserved label %r", label)
            continue
        instruction = str(raw.get("instruction", "")).strip()
        if not instruction:
            continue

        typed = str(raw.get("proves_done", "")).strip() == "typed"
        action = GuidanceAction.TYPE if typed else GuidanceAction.CLICK
        expected_text = str(raw.get("expected_text", "")).strip()
        if typed and expected_text:
            verify = VerificationSpec(
                kind=VerificationKind.REQUESTED_VALUE,
                expected_value=expected_text,
                value_match=ValueMatchMode.SEMANTIC,
                pending_hint=f"{instruction}.",
                mismatch_hint=(
                    f"That doesn't match. Enter “{expected_text}” as instructed."
                ),
            )
        elif typed:
            verify = VerificationSpec(
                kind=VerificationKind.FOCUS_VALUE_PRESENT,
                pending_hint=f"{instruction}.",
            )
        else:
            verify = VerificationSpec(
                kind=VerificationKind.TARGET_FOCUSED,
                pending_hint=f"{instruction}.",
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

    parsed = understand_goal(goal)
    return Plan(
        intent="model_authored",
        summary=str(payload.get("summary", "")).strip() or goal,
        goal=goal,
        parsed_goal=parsed,
        success_condition=parsed.success_condition,
        steps=steps,
    )
