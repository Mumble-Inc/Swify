"""What Swify knows about the screen right now.

An observation is the desktop client's report of the world at one instant. It carries
its own identity so that a late-arriving observation can be recognised and discarded
rather than applied to whatever step happens to be active.

Accessibility is the primary source; a captured frame is only attached when
Accessibility cannot describe the frontmost window.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.common import TargetBounds, utc_now


def _humanize_ax(token: str) -> str:
    """AXSearchField → 'search field'. Leaves ordinary labels unchanged."""
    if not token:
        return ""
    if token.startswith("AX") and len(token) > 2 and token[2].isupper():
        rest = token[2:]
        parts: list[str] = []
        buf = ""
        for ch in rest:
            if ch.isupper() and buf:
                parts.append(buf)
                buf = ch
            else:
                buf += ch
        if buf:
            parts.append(buf)
        return " ".join(parts).lower()
    return token


class AxAvailability(StrEnum):
    OK = "ok"
    PERMISSION_DENIED = "permission_denied"
    NO_FRONTMOST_WINDOW = "no_frontmost_window"
    UNSUPPORTED = "unsupported"


class AxElement(BaseModel):
    """One interactive element, in logical top-left global display coordinates."""

    id: str
    role: str = ""
    subrole: str = ""
    label: str = ""
    title: str = ""
    description: str = ""
    placeholder: str = ""
    value: str = ""
    focused: bool = False
    enabled: bool = True
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    depth: int = 0
    in_web_area: bool = False

    @property
    def bounds(self) -> TargetBounds:
        return TargetBounds(
            x=int(round(self.x)),
            y=int(round(self.y)),
            width=int(round(self.width)),
            height=int(round(self.height)),
        )

    def searchable_text(self) -> str:
        """All human-readable identity for this element, lowercased."""
        parts = (
            self.label,
            self.title,
            self.description,
            self.placeholder,
            _humanize_ax(self.subrole),
            _humanize_ax(self.role),
        )
        return " ".join(p for p in parts if p).lower()


class AxSnapshot(BaseModel):
    availability: AxAvailability = AxAvailability.UNSUPPORTED
    app_name: str = ""
    pid: int = 0
    window_title: str = ""
    window_x: float = 0.0
    window_y: float = 0.0
    window_width: float = 0.0
    window_height: float = 0.0
    elements: list[AxElement] = Field(default_factory=list)
    elapsed_ms: float = 0.0
    truncated: bool = False

    @property
    def usable(self) -> bool:
        """True when this snapshot can support grounding on its own."""
        return self.availability == AxAvailability.OK and bool(self.elements)


class AxFocus(BaseModel):
    """The focused element. Cheap enough to sample while waiting for the user."""

    availability: AxAvailability = AxAvailability.UNSUPPORTED
    app_name: str = ""
    role: str = ""
    subrole: str = ""
    label: str = ""
    value: str = ""
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    window_title: str = ""

    def searchable_text(self) -> str:
        return " ".join(
            p for p in (self.label, _humanize_ax(self.subrole), _humanize_ax(self.role)) if p
        ).lower()


class CapturedFrame(BaseModel):
    """A real screenshot on disk. Never synthesised."""

    frame_id: str
    path: str
    width: int
    height: int
    scale_factor: float = 1.0
    logical_width: float = 0.0
    logical_height: float = 0.0
    origin_x: int = 0
    origin_y: int = 0
    display_id: int = 0
    display_name: str = ""
    is_primary: bool = True
    captured_at_ms: int = 0


class DisplayInfo(BaseModel):
    """Geometry of the display the overlay covers."""

    logical_x: float = 0.0
    logical_y: float = 0.0
    logical_width: float = 0.0
    logical_height: float = 0.0
    physical_width: int = 0
    physical_height: int = 0
    scale_factor: float = 1.0


class Observation(BaseModel):
    """One report of screen state, with identity for staleness checks."""

    observation_id: str
    #: The step the client was displaying when it took this reading.
    #:
    #: Staleness is decided by this, not by comparing timestamps: the client and server
    #: are separate processes, and a clock comparison would make correctness depend on
    #: their clocks agreeing. `None` means "not tied to a step" (e.g. the reading taken
    #: when a lesson is first submitted).
    for_step_id: str | None = None
    ax: AxSnapshot = Field(default_factory=AxSnapshot)
    focus: AxFocus | None = None
    frame: CapturedFrame | None = None
    display: DisplayInfo = Field(default_factory=DisplayInfo)
    captured_at: datetime = Field(default_factory=utc_now)

    @property
    def frame_ref(self) -> str:
        return self.frame.path if self.frame else ""

    @property
    def frame_id(self) -> str:
        return self.frame.frame_id if self.frame else ""
