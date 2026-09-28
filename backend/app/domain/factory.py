"""Build a domain `Observation` from a client payload."""

from __future__ import annotations

from app.domain.observation import AxSnapshot, Observation
from app.schemas.requests import ObservationPayload


def observation_from_payload(payload: ObservationPayload) -> Observation:
    """Normalise a client report into the domain model.

    A focus-only report (the cheap poll) still needs an `ax` field so downstream code
    has one shape to handle; it is left empty rather than fabricated, and `usable`
    stays False so it can never be mistaken for a groundable snapshot.
    """
    snapshot = payload.ax or AxSnapshot(
        availability=(
            payload.focus.availability if payload.focus else AxSnapshot().availability
        ),
        app_name=payload.focus.app_name if payload.focus else "",
        window_title=payload.focus.window_title if payload.focus else "",
    )
    return Observation(
        observation_id=payload.observation_id,
        for_step_id=payload.for_step_id,
        ax=snapshot,
        focus=payload.focus,
        frame=payload.frame,
        display=payload.display,
    )
