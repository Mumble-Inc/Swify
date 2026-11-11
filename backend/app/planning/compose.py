"""Compose a state-aware plan from a parsed goal and live observation."""

from __future__ import annotations

from app.domain.goal import GoalIntent, ParsedGoal
from app.domain.observation import Observation
from app.domain.plan import (
    Plan,
    PlannedStep,
    ValueMatchMode,
    VerificationKind,
    VerificationSpec,
)
from app.planning import browser
from app.planning.capabilities import (
    click_and_verify,
    enter_value,
    focus_control,
    navigate_to_host,
    reindex,
)
from app.planning.errors import PlanningError
from app.planning.queries import (
    BROWSER_ADDRESS_FIELD,
    FIND_TRAINS_CONTROL,
    JOURNEY_DATE_FIELD,
    JOURNEY_DESTINATION_FIELD,
    JOURNEY_ORIGIN_FIELD,
    PAGE_SEARCH_INPUT,
)
from app.planning.state import (
    field_satisfied,
    host_matches,
    page_signals,
    web_search_satisfied,
)
from app.schemas.common import GuidanceAction

_TRAIN_RESULT_SIGNALS = (
    "train",
    "availability",
    "running",
    "departure",
    "class",
    "quota",
)


def compose_plan(parsed: ParsedGoal, observation: Observation) -> Plan:
    if parsed.intent == GoalIntent.WEB_SEARCH:
        return _compose_web_search(parsed, observation)
    if parsed.intent == GoalIntent.OPEN_SITE:
        return _compose_open_site(parsed, observation)
    if parsed.intent == GoalIntent.TRAIN_JOURNEY:
        return _compose_train_journey(parsed, observation)
    raise PlanningError(
        "I need a clearer goal, or bring the app you want help with to the front."
    )


def _compose_web_search(parsed: ParsedGoal, observation: Observation) -> Plan:
    query = parsed.search_query
    if web_search_satisfied(observation, query):
        return Plan(
            intent=parsed.intent.value,
            summary=parsed.success_condition,
            goal=parsed.raw,
            parsed_goal=parsed,
            goal_already_satisfied=True,
            steps=[],
        )

    steps: list[PlannedStep] = []
    if not browser.on_search_engine(observation):
        steps.extend(
            navigate_to_host(
                step_id_prefix="reach-search-engine",
                index=len(steps),
                host="google.com",
                url_to_type="google.com",
                address_target=BROWSER_ADDRESS_FIELD,
            )
        )

    if not web_search_satisfied(observation, query):
        steps.append(
            focus_control(
                step_id="focus-search-input",
                index=len(steps),
                title="Focus the search box",
                instruction="Click the search box",
                target=PAGE_SEARCH_INPUT,
                pending_hint="Click the highlighted search box.",
            )
        )
        instruction = (
            f"Type “{query}” and press Return"
            if query
            else "Type what you want to find, then press Return"
        )
        steps.append(
            PlannedStep(
                id="submit-search",
                index=len(steps),
                title="Run the search",
                instruction=instruction,
                action=GuidanceAction.TYPE,
                target=PAGE_SEARCH_INPUT,
                verify=VerificationSpec(
                    kind=VerificationKind.SEARCH_QUERY_SUBMITTED,
                    expected_value=query,
                    value_match=(
                        ValueMatchMode.SEMANTIC if query else ValueMatchMode.UNCONSTRAINED
                    ),
                    pending_hint=instruction + ".",
                    mismatch_hint=(
                        f"That search doesn't match the requested topic. "
                        f"Try searching for “{query}”."
                        if query
                        else "That doesn't look like the search we need."
                    ),
                ),
            )
        )

    steps = reindex(steps)
    return Plan(
        intent=parsed.intent.value,
        summary=f"Search the web for {query}" if query else "Run a web search",
        goal=parsed.raw,
        parsed_goal=parsed,
        success_condition=parsed.success_condition,
        steps=steps,
    )


def _compose_open_site(parsed: ParsedGoal, observation: Observation) -> Plan:
    host = parsed.site.replace("https://", "").replace("http://", "").strip("/")
    if host_matches(observation, host):
        return Plan(
            intent=parsed.intent.value,
            summary=parsed.success_condition,
            goal=parsed.raw,
            parsed_goal=parsed,
            goal_already_satisfied=True,
            steps=[],
        )

    steps = navigate_to_host(
        step_id_prefix="open-site",
        index=0,
        host=host,
        url_to_type=host,
        address_target=BROWSER_ADDRESS_FIELD,
    )
    return Plan(
        intent=parsed.intent.value,
        summary=f"Open {host}",
        goal=parsed.raw,
        parsed_goal=parsed,
        success_condition=parsed.success_condition,
        steps=steps,
    )


def _compose_train_journey(parsed: ParsedGoal, observation: Observation) -> Plan:
    host = parsed.destination_host or "irctc.co.in"
    on_site = host_matches(observation, host)
    if not browser.is_browser(observation) and not on_site and observation.ax.usable:
        raise PlanningError(
            "Open a browser and go to the booking site, then ask me again."
        )

    origin = parsed.from_station
    dest = parsed.to_station
    if not origin or not dest:
        raise PlanningError(
            "Tell me both stations, for example "
            "“train from Chennai to Bangalore on IRCTC”."
        )

    if page_signals(observation, _TRAIN_RESULT_SIGNALS) and host_matches(observation, host):
        if field_satisfied(observation, JOURNEY_ORIGIN_FIELD, origin) and field_satisfied(
            observation, JOURNEY_DESTINATION_FIELD, dest
        ):
            return Plan(
                intent=parsed.intent.value,
                summary=parsed.success_condition,
                goal=parsed.raw,
                parsed_goal=parsed,
                goal_already_satisfied=True,
                steps=[],
            )

    steps: list[PlannedStep] = []
    if not host_matches(observation, host):
        steps.extend(
            navigate_to_host(
                step_id_prefix="reach-booking-site",
                index=len(steps),
                host=host,
                url_to_type=host,
                address_target=BROWSER_ADDRESS_FIELD,
            )
        )

    if not field_satisfied(observation, JOURNEY_ORIGIN_FIELD, origin):
        steps.append(
            focus_control(
                step_id="focus-origin",
                index=len(steps),
                title="Departure station",
                instruction="Click the From station field",
                target=JOURNEY_ORIGIN_FIELD,
            )
        )
        steps.append(
            enter_value(
                step_id="enter-origin",
                index=len(steps),
                title="Enter departure",
                instruction=f"Enter {origin} as the departure station",
                target=JOURNEY_ORIGIN_FIELD,
                expected_value=origin,
                pending_hint=f"Type {origin} and pick it from suggestions if shown.",
            )
        )

    if not field_satisfied(observation, JOURNEY_DESTINATION_FIELD, dest):
        steps.append(
            focus_control(
                step_id="focus-destination",
                index=len(steps),
                title="Destination station",
                instruction="Click the To station field",
                target=JOURNEY_DESTINATION_FIELD,
            )
        )
        steps.append(
            enter_value(
                step_id="enter-destination",
                index=len(steps),
                title="Enter destination",
                instruction=f"Enter {dest} as the destination station",
                target=JOURNEY_DESTINATION_FIELD,
                expected_value=dest,
                pending_hint=f"Type {dest} and pick it from suggestions if shown.",
            )
        )

    if parsed.journey_date and not field_satisfied(
        observation, JOURNEY_DATE_FIELD, parsed.journey_date
    ):
        steps.append(
            focus_control(
                step_id="focus-date",
                index=len(steps),
                title="Journey date",
                instruction="Click the journey date field",
                target=JOURNEY_DATE_FIELD,
            )
        )
        steps.append(
            enter_value(
                step_id="enter-date",
                index=len(steps),
                title="Enter date",
                instruction=f"Select or enter {parsed.journey_date}",
                target=JOURNEY_DATE_FIELD,
                expected_value=parsed.journey_date,
            )
        )

    if not page_signals(observation, _TRAIN_RESULT_SIGNALS):
        steps.append(
            click_and_verify(
                step_id="search-trains",
                index=len(steps),
                title="Search trains",
                instruction="Click Find Trains / Search",
                target=FIND_TRAINS_CONTROL,
                verify=VerificationSpec(
                    kind=VerificationKind.PAGE_SIGNAL,
                    expected=list(_TRAIN_RESULT_SIGNALS[:4]),
                    pending_hint="Click the control that searches for trains.",
                ),
            )
        )

    steps.append(
        PlannedStep(
            id="booking-safety-stop",
            index=len(steps),
            title="Stop before booking",
            instruction=(
                "Review train options. Swify stops before payment or final booking."
            ),
            action=GuidanceAction.OBSERVE,
            target=None,
            verify=VerificationSpec(
                kind=VerificationKind.PAGE_SIGNAL,
                expected=list(_TRAIN_RESULT_SIGNALS[:2]),
                pending_hint="Choose a train if you like; do not complete payment here.",
            ),
        )
    )

    steps = reindex(steps)
    return Plan(
        intent=parsed.intent.value,
        summary=f"Search trains from {origin} to {dest}",
        goal=parsed.raw,
        parsed_goal=parsed,
        success_condition=parsed.success_condition,
        steps=steps,
    )
