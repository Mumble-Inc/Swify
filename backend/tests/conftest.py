"""Test fixtures.

Nothing here reaches the network. `llm.available()` is forced off by default so a
developer's real `SWIFY_OPENROUTER_API_KEY` cannot make the suite slow or
non-deterministic — the previous suite took 140 s because it called OpenRouter for
real.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.deps import reset_for_tests
from app.domain.observation import (
    AxAvailability,
    AxElement,
    AxFocus,
    AxSnapshot,
    CapturedFrame,
    DisplayInfo,
    Observation,
)
from app.main import create_app

#: The display used across tests: 1470x956 logical at 2x, i.e. a 14" MacBook Pro.
DISPLAY = DisplayInfo(
    logical_x=0,
    logical_y=0,
    logical_width=1470,
    logical_height=956,
    physical_width=2940,
    physical_height=1912,
    scale_factor=2.0,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.llm.client.available", lambda: False)


@pytest.fixture(autouse=True)
def fresh_lifecycle():
    return reset_for_tests()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def element(
    role: str,
    label: str,
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    depth: int = 3,
    in_web_area: bool = False,
    focused: bool = False,
    value: str = "",
    enabled: bool = True,
) -> AxElement:
    return AxElement(
        id=f"{role}:{int(x)}:{int(y)}:{int(width)}:{int(height)}",
        role=role,
        label=label,
        description=label,
        value=value,
        focused=focused,
        enabled=enabled,
        x=x,
        y=y,
        width=width,
        height=height,
        depth=depth,
        in_web_area=in_web_area,
    )


#: Real values measured from Safari on macOS 26 via the Accessibility API.
SAFARI_ADDRESS_BAR = element(
    "AXTextField", "smart search field", 460, 55, 541, 31, depth=3
)


def safari_snapshot(
    *,
    url: str = "https://example.com/",
    extra: list[AxElement] | None = None,
    window_title: str = "Example",
) -> AxSnapshot:
    address = SAFARI_ADDRESS_BAR.model_copy(update={"value": url})
    elements = [
        # Toolbar buttons that must not win: right role-family, wrong role or label.
        element("AXButton", "Go back", 171, 45, 36, 36, depth=4),
        element("AXButton", "Go forward", 208, 45, 36, 36, depth=4),
        element("AXButton", "Page Menu", 438, 49, 30, 29, depth=4),
        address,
        element("AXButton", "New Tab", 1386, 37, 37, 52, depth=3),
    ]
    if extra:
        elements.extend(extra)
    return AxSnapshot(
        availability=AxAvailability.OK,
        app_name="Safari",
        pid=656,
        window_title=window_title,
        window_x=0,
        window_y=37,
        window_width=1470,
        window_height=839,
        elements=elements,
    )


def observation(
    snapshot: AxSnapshot | None = None,
    *,
    observation_id: str = "obs-1",
    focus: AxFocus | None = None,
    frame: CapturedFrame | None = None,
    for_step_id: str | None = None,
) -> Observation:
    return Observation(
        observation_id=observation_id,
        for_step_id=for_step_id,
        ax=snapshot if snapshot is not None else safari_snapshot(),
        focus=focus,
        frame=frame,
        display=DISPLAY,
    )


def focus_on(
    element_: AxElement,
    *,
    window_title: str = "Example",
    value: str | None = None,
) -> AxFocus:
    return AxFocus(
        availability=AxAvailability.OK,
        app_name="Safari",
        role=element_.role,
        label=element_.label,
        value=value if value is not None else element_.value,
        x=element_.x,
        y=element_.y,
        width=element_.width,
        height=element_.height,
        window_title=window_title,
    )


def focus_nowhere(*, window_title: str = "Example") -> AxFocus:
    return AxFocus(
        availability=AxAvailability.OK,
        app_name="Safari",
        role="AXGroup",
        label="",
        window_title=window_title,
    )
