"""The task lifecycle: phases, exactly-once advancement, and stale-event rejection."""

from __future__ import annotations


import pytest

from app.domain.observation import AxAvailability, AxSnapshot
from app.schemas.common import StepStatus, TaskPhase, utc_now
from app.services.lifecycle import LifecycleService
from app.ws.manager import ConnectionManager
from tests.conftest import (
    SAFARI_ADDRESS_BAR,
    element,
    focus_nowhere,
    focus_on,
    observation,
    safari_snapshot,
)

GOAL = "use google to find information"

STEP_ADDR_FOCUS = "reach-search-engine-focus-address"
STEP_NAV_GOOGLE = "reach-search-engine-navigate"
STEP_SEARCH_FOCUS = "focus-search-input"
STEP_SUBMIT_SEARCH = "submit-search"


class RecordingWs(ConnectionManager):
    """Captures broadcasts so tests can assert on the event stream."""

    def __init__(self) -> None:
        super().__init__()
        self.events: list[dict] = []

    async def broadcast(self, session_id: str, message: dict) -> None:
        self.events.append(message)

    def of_type(self, kind: str) -> list[dict]:
        return [e for e in self.events if e["type"] == kind]


@pytest.fixture
def ws() -> RecordingWs:
    return RecordingWs()


@pytest.fixture
def service(ws: RecordingWs) -> LifecycleService:
    return LifecycleService(ws)


def google_search_box():
    return element(
        "AXTextField", "Search", 435, 340, 600, 44, depth=9, in_web_area=True
    )


async def start(service: LifecycleService, obs=None, *, goal: str = GOAL):
    session = service.create_session()
    return await service.start_lesson(session, goal, obs or observation())


class TestLessonStart:
    async def test_plans_navigation_then_search_when_not_on_google(self, service):
        task = await start(service)
        assert [s.spec.id for s in task.steps] == [
            STEP_ADDR_FOCUS,
            STEP_NAV_GOOGLE,
            STEP_SEARCH_FOCUS,
            STEP_SUBMIT_SEARCH,
        ]

    async def test_focusing_the_address_bar_advances_only_its_own_step(
        self, service, ws
    ):
        # Regression: the address bar's "smart search field" label also matched the
        # page-search step, so one focus change advanced three steps at once.
        task = await start(service)
        await service.submit_observation(
            task.task_id,
            observation(
                observation_id="o2",
                focus=focus_on(SAFARI_ADDRESS_BAR),
            ),
        )
        assert [e["payload"]["step_id"] for e in ws.of_type("step_completed")] == [
            STEP_ADDR_FOCUS
        ]
        assert task.current.spec.id == STEP_NAV_GOOGLE

    async def test_plan_and_verifier_agree_when_the_title_shows_google(self, service):
        # The address bar is mid-edit, so its value is not a URL; the title is the
        # only signal that Google is already open. Planning must use it too, or the
        # navigation step would be planned and then pass instantly.
        editing = safari_snapshot(url="goog", window_title="Google")
        task = await start(service, observation(editing))
        assert STEP_NAV_GOOGLE not in [s.spec.id for s in task.steps]

    async def test_skips_navigation_when_already_on_google(self, service):
        obs = observation(
            safari_snapshot(
                url="https://www.google.com/",
                window_title="Google",
                extra=[google_search_box()],
            )
        )
        task = await start(service, obs)
        assert [s.spec.id for s in task.steps] == [STEP_SEARCH_FOCUS, STEP_SUBMIT_SEARCH]

    async def test_first_step_is_guided_and_waiting(self, service, ws):
        task = await start(service)
        assert task.phase == TaskPhase.WAITING_FOR_USER
        guides = ws.of_type("guide")
        assert len(guides) == 1
        payload = guides[0]["payload"]
        assert payload["step_id"] == STEP_ADDR_FOCUS
        assert payload["instruction"] == "Click the address bar"
        assert payload["target"] == {"x": 460, "y": 55, "width": 541, "height": 31}
        assert payload["target_found"] is True
        assert payload["coordinate_space"] == "logical_global"

    async def test_failed_planning_produces_user_facing_copy(self, service, ws):
        blank = observation(AxSnapshot(availability=AxAvailability.PERMISSION_DENIED))
        session = service.create_session()
        task = await service.start_lesson(session, "do something in figma", blank)
        assert task.phase == TaskPhase.FAILED
        message = ws.of_type("task_failed")[0]["payload"]["message"]
        assert "accessibility" in message.lower()
        assert "system settings" in message.lower()
        # No internal reasons leak to the user.
        assert "accessibility_unavailable" not in message
        assert "None" not in message


class TestExactlyOnceAdvancement:
    async def test_step_advances_once_on_the_first_passing_observation(
        self, service, ws
    ):
        task = await start(service)
        focused = observation(
            observation_id="obs-2", focus=focus_on(SAFARI_ADDRESS_BAR)
        )
        await service.submit_observation(task.task_id, focused)

        assert len(ws.of_type("step_completed")) == 1
        assert task.steps[0].status == StepStatus.COMPLETED
        assert task.current.spec.id == STEP_NAV_GOOGLE

    async def test_repeating_the_same_observation_does_not_advance_twice(
        self, service, ws
    ):
        task = await start(service)
        focused = observation(
            observation_id="obs-2", focus=focus_on(SAFARI_ADDRESS_BAR)
        )
        for _ in range(5):
            await service.submit_observation(task.task_id, focused)

        completed = [
            e
            for e in ws.of_type("step_completed")
            if e["payload"]["step_id"] == STEP_ADDR_FOCUS
        ]
        assert len(completed) == 1
        assert task.current.spec.id == STEP_NAV_GOOGLE

    async def test_concurrent_observations_advance_once(self, service, ws):
        import asyncio

        task = await start(service)
        obs = [
            observation(observation_id=f"obs-{i}", focus=focus_on(SAFARI_ADDRESS_BAR))
            for i in range(8)
        ]
        await asyncio.gather(
            *(service.submit_observation(task.task_id, o) for o in obs)
        )
        completed = [
            e
            for e in ws.of_type("step_completed")
            if e["payload"]["step_id"] == STEP_ADDR_FOCUS
        ]
        assert len(completed) == 1

    async def test_advanced_flag_blocks_a_late_duplicate(self, service, ws):
        task = await start(service)
        await service.submit_observation(
            task.task_id,
            observation(observation_id="obs-2", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        first_step = task.steps[0]
        assert first_step.advanced

        # Same evidence arriving again after the step is behind us.
        await service.submit_observation(
            task.task_id,
            observation(observation_id="obs-3", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        completed = [
            e
            for e in ws.of_type("step_completed")
            if e["payload"]["step_id"] == STEP_ADDR_FOCUS
        ]
        assert len(completed) == 1

    async def test_focus_only_advance_does_not_ground_against_the_previous_page(
        self, service, ws
    ):
        task = await start(service)
        await service.submit_observation(
            task.task_id,
            observation(
                AxSnapshot(availability=AxAvailability.OK),
                observation_id="o2",
                focus=focus_on(SAFARI_ADDRESS_BAR),
            ),
        )
        assert task.current.spec.id == STEP_NAV_GOOGLE
        requests = ws.of_type("observation_request")
        assert requests, "a focus-only poll must not reuse the previous page's tree"
        assert requests[-1]["payload"]["step_id"] == STEP_NAV_GOOGLE
        nav_guides = [
            g
            for g in ws.of_type("guide")
            if g["payload"]["step_id"] == STEP_NAV_GOOGLE
        ]
        assert nav_guides == []


class TestStaleObservations:
    async def test_observation_tagged_for_another_step_is_discarded(self, service, ws):
        task = await start(service)
        # A reading the client took while still showing a later step.
        stale = observation(
            observation_id="stale",
            for_step_id=STEP_SUBMIT_SEARCH,
            focus=focus_on(SAFARI_ADDRESS_BAR),
        )
        await service.submit_observation(task.task_id, stale)

        assert ws.of_type("step_completed") == []
        assert task.current.spec.id == STEP_ADDR_FOCUS

    async def test_untagged_observation_is_accepted(self, service, ws):
        # The reading submitted with the goal has no step to tag.
        task = await start(service)
        await service.submit_observation(
            task.task_id,
            observation(observation_id="o2", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        assert task.current.spec.id == STEP_NAV_GOOGLE

    async def test_evidence_in_flight_across_an_advance_is_discarded(self, service, ws):
        task = await start(service)
        await service.submit_observation(
            task.task_id,
            observation(
                observation_id="o2",
                for_step_id=STEP_ADDR_FOCUS,
                focus=focus_on(SAFARI_ADDRESS_BAR),
            ),
        )
        assert task.current.spec.id == STEP_NAV_GOOGLE

        # A second reading for step 1 that was already in flight when it advanced.
        before = len(ws.of_type("step_completed"))
        await service.submit_observation(
            task.task_id,
            observation(
                observation_id="o3",
                for_step_id=STEP_ADDR_FOCUS,
                focus=focus_on(SAFARI_ADDRESS_BAR),
            ),
        )
        assert len(ws.of_type("step_completed")) == before
        assert task.current.spec.id == STEP_NAV_GOOGLE

    async def test_snapshot_tagged_for_observation_request_step_is_accepted(
        self, service, ws
    ):
        task = await start(service)
        # Focus polls carry no usable AX tree; step 2 needs a fresh snapshot.
        focus_only = observation(
            AxSnapshot(availability=AxAvailability.OK, app_name="Safari", pid=656, elements=[]),
            observation_id="o2",
            focus=focus_on(SAFARI_ADDRESS_BAR),
        )
        await service.submit_observation(task.task_id, focus_only)
        assert len(ws.of_type("step_completed")) == 1
        assert task.current.spec.id == STEP_NAV_GOOGLE
        assert ws.of_type("observation_request")[-1]["payload"]["step_id"] == (
            STEP_NAV_GOOGLE
        )

        google = safari_snapshot(
            url="https://www.google.com/",
            window_title="Google",
            extra=[google_search_box()],
        )
        await service.submit_observation(
            task.task_id,
            observation(
                google,
                observation_id="o3",
                for_step_id=STEP_NAV_GOOGLE,
            ),
        )
        nav_guides = [
            g
            for g in ws.of_type("guide")
            if g["payload"]["step_id"] == STEP_NAV_GOOGLE
        ]
        assert nav_guides, "step-2 guide must follow a correctly tagged snapshot"

        stale = observation(
            google,
            observation_id="o3-stale",
            for_step_id=STEP_ADDR_FOCUS,
        )
        before = len(ws.of_type("step_completed"))
        await service.submit_observation(task.task_id, stale)
        assert len(ws.of_type("step_completed")) == before

    async def test_evidence_for_a_previous_step_does_not_advance_the_new_one(
        self, service, ws
    ):
        task = await start(service)
        # Complete step 1 by focusing the address bar.
        await service.submit_observation(
            task.task_id,
            observation(observation_id="o2", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        assert task.current.spec.id == STEP_NAV_GOOGLE

        # The same address-bar focus must not satisfy "go to Google", whose
        # requirement is a page title.
        await service.submit_observation(
            task.task_id,
            observation(observation_id="o3", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        assert task.current.spec.id == STEP_NAV_GOOGLE

    async def test_task_ignores_observations_after_completion(self, service, ws):
        obs = observation(
            safari_snapshot(
                url="https://www.google.com/",
                window_title="Google",
                extra=[google_search_box()],
            )
        )
        task = await start(service, obs)
        await service.submit_observation(
            task.task_id,
            observation(
                safari_snapshot(
                    url="https://www.google.com/",
                    window_title="Google",
                    extra=[google_search_box()],
                ),
                observation_id="o2",
                focus=focus_on(google_search_box(), window_title="Google"),
            ),
        )
        await service.submit_observation(
            task.task_id,
            observation(
                observation_id="o3",
                focus=focus_nowhere(window_title="cats - Google Search"),
            ),
        )
        assert task.phase == TaskPhase.COMPLETED

        before = len(ws.events)
        await service.submit_observation(
            task.task_id,
            observation(observation_id="o4", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        assert len(ws.events) == before, "a completed task must not emit further events"


class TestSearchQueryMismatch:
    async def test_wrong_query_does_not_complete_or_advance(self, service, ws):
        google = safari_snapshot(
            url="https://www.google.com/",
            window_title="Google",
            extra=[google_search_box()],
        )
        task = await start(
            service,
            observation(google),
            goal="Search for beginner Swift tutorials",
        )
        # Skip to STEP_SUBMIT_SEARCH: focus address, navigate, focus search box.
        await service.submit_observation(
            task.task_id,
            observation(observation_id="o2", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        await service.submit_observation(
            task.task_id,
            observation(google, observation_id="o3", focus=focus_nowhere(window_title="Google")),
        )
        await service.submit_observation(
            task.task_id,
            observation(
                google,
                observation_id="o4",
                focus=focus_on(google_search_box(), window_title="Google"),
            ),
        )
        assert task.current.spec.id == STEP_SUBMIT_SEARCH
        before_completed = len(ws.of_type("step_completed"))

        await service.submit_observation(
            task.task_id,
            observation(
                observation_id="o5",
                focus=focus_nowhere(window_title="cute puppy pictures - Google Search"),
            ),
        )
        assert task.current.spec.id == STEP_SUBMIT_SEARCH
        assert task.phase != TaskPhase.COMPLETED
        assert len(ws.of_type("step_completed")) == before_completed
        assert len(ws.of_type("task_completed")) == 0
        recovery = [
            g for g in ws.of_type("guide") if "doesn't match" in g["payload"]["instruction"].lower()
        ]
        assert recovery, "user should get recovery guidance"

        await service.submit_observation(
            task.task_id,
            observation(
                observation_id="o6",
                focus=focus_nowhere(
                    window_title="beginner Swift tutorials - Google Search"
                ),
            ),
        )
        assert task.phase == TaskPhase.COMPLETED


class TestFullGoogleFlow:
    async def test_walks_every_step_to_completion(self, service, ws):
        task = await start(service)

        # 1. Click the address bar.
        await service.submit_observation(
            task.task_id,
            observation(observation_id="o2", focus=focus_on(SAFARI_ADDRESS_BAR)),
        )
        assert task.current.spec.id == STEP_NAV_GOOGLE

        # 2. Type google.com and press Return; the page title becomes "Google".
        google = safari_snapshot(
            url="https://www.google.com/",
            window_title="Google",
            extra=[google_search_box()],
        )
        await service.submit_observation(
            task.task_id,
            observation(google, observation_id="o3", focus=focus_nowhere(window_title="Google")),
        )
        assert task.current.spec.id == STEP_SEARCH_FOCUS

        # The new step is grounded against the Google page, not the old frame.
        guide = ws.of_type("guide")[-1]["payload"]
        assert guide["target"] == {"x": 435, "y": 340, "width": 600, "height": 44}

        # 3. Click the search box.
        await service.submit_observation(
            task.task_id,
            observation(
                google,
                observation_id="o4",
                focus=focus_on(google_search_box(), window_title="Google"),
            ),
        )
        assert task.current.spec.id == STEP_SUBMIT_SEARCH

        # 4. Type a query and press Return.
        await service.submit_observation(
            task.task_id,
            observation(
                observation_id="o5",
                focus=focus_nowhere(window_title="swift tutorial - Google Search"),
            ),
        )
        assert task.phase == TaskPhase.COMPLETED
        assert len(ws.of_type("task_completed")) == 1
        assert len(ws.of_type("step_completed")) == 4

    async def test_every_step_advances_exactly_once_across_the_flow(self, service, ws):
        task = await start(service)
        google = safari_snapshot(
            url="https://www.google.com/",
            window_title="Google",
            extra=[google_search_box()],
        )
        # Each observation is delivered three times, as a flaky client would.
        deliveries = [
            observation(observation_id="o2", focus=focus_on(SAFARI_ADDRESS_BAR)),
            observation(google, observation_id="o3", focus=focus_nowhere(window_title="Google")),
            observation(
                google,
                observation_id="o4",
                focus=focus_on(google_search_box(), window_title="Google"),
            ),
            observation(
                observation_id="o5",
                focus=focus_nowhere(window_title="x - Google Search"),
            ),
        ]
        for obs in deliveries:
            for _ in range(3):
                await service.submit_observation(task.task_id, obs)

        step_ids = [e["payload"]["step_id"] for e in ws.of_type("step_completed")]
        assert step_ids == [
            STEP_ADDR_FOCUS,
            STEP_NAV_GOOGLE,
            STEP_SEARCH_FOCUS,
            STEP_SUBMIT_SEARCH,
        ]


class TestGroundingFailureIsHonest:
    def bare_safari(self) -> AxSnapshot:
        # Safari is frontmost but its toolbar is not exposed (e.g. full-screen video).
        return AxSnapshot(
            availability=AxAvailability.OK,
            app_name="Safari",
            window_title="Video",
            window_width=1470,
            window_height=956,
            elements=[element("AXButton", "Play", 700, 500, 60, 60)],
        )

    async def test_first_failure_asks_for_a_fresh_reading(self, service, ws):
        session = service.create_session()
        task = await service.start_lesson(session, GOAL, observation(self.bare_safari()))
        assert task.phase == TaskPhase.CAPTURING
        assert ws.of_type("observation_request")
        assert ws.of_type("guide") == [], "must not claim failure before re-reading"

    async def test_second_failure_says_what_to_do(self, service, ws):
        session = service.create_session()
        task = await service.start_lesson(session, GOAL, observation(self.bare_safari()))
        await service.submit_observation(
            task.task_id,
            observation(self.bare_safari(), observation_id="o2"),
        )
        guide = ws.of_type("guide")[0]["payload"]
        assert guide["target_found"] is False
        assert guide["target"] is None
        assert "couldn't find" in guide["instruction"].lower()
        assert guide["recoverable"] is True
        # No internal vocabulary reaches the user.
        for leak in ("no_confident_match", "target=null", "None", "AXTextField"):
            assert leak not in guide["instruction"]

    async def test_recovers_when_the_control_appears(self, service, ws):
        session = service.create_session()
        task = await service.start_lesson(session, GOAL, observation(self.bare_safari()))
        # The user brings the toolbar back; the retry reading has it.
        await service.submit_observation(
            task.task_id, observation(observation_id="o2")
        )
        guide = ws.of_type("guide")[-1]["payload"]
        assert guide["target_found"] is True
        assert guide["target"] == {"x": 460, "y": 55, "width": 541, "height": 31}

    async def test_a_missing_target_never_becomes_a_fake_rectangle(self, service, ws):
        bare = AxSnapshot(
            availability=AxAvailability.OK,
            app_name="Safari",
            window_width=1470,
            window_height=956,
            elements=[],
        )
        session = service.create_session()
        task = await service.start_lesson(session, GOAL, observation(bare))
        await service.submit_observation(
            task.task_id, observation(bare, observation_id="o2")
        )
        for guide in ws.of_type("guide"):
            assert guide["payload"]["target"] is None
