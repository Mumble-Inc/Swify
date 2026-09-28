"""Vision fallback for grounding.

Used only when Accessibility cannot describe the frontmost window — an app that
exposes no tree, or a permission the user has declined. A VLM estimates bounds from
pixels, so its output is less precise than Accessibility's and is weighted below it.

The model is asked for exactly one rectangle for one described control. It is not
asked to enumerate the screen, classify roles, or decide what the user should do next:
those either come from Accessibility or are not needed.
"""

from __future__ import annotations

import logging

from app.domain.coordinates import screenshot_to_logical_global
from app.domain.observation import Observation
from app.domain.plan import TargetQuery
from app.grounding.engine import Candidate
from app.grounding.evidence import Evidence
from app.http.frames import frame_file
from app.llm import client as llm
from app.llm.json_output import parse_json_object
from app.schemas.common import TargetBounds

logger = logging.getLogger(__name__)

#: Refuse frames larger than this; a malformed path should not exhaust memory.
MAX_FRAME_BYTES = 24 * 1024 * 1024

_SYSTEM = """You locate a single user-interface control in a screenshot.

Reply with JSON only:
{"found": true, "x": <int>, "y": <int>, "width": <int>, "height": <int>, \
"label": "<visible text>"}

Coordinates are pixels in the image you were given, with the origin at its top-left.
Return the tight bounding box of the control itself — not the toolbar, panel, or window
containing it.

If the control is not visible, reply {"found": false}."""


def _read_frame(path: str) -> bytes | None:
    frame = frame_file(path)
    if frame is None:
        if path:
            logger.warning("frame path rejected")
        return None
    try:
        if frame.stat().st_size > MAX_FRAME_BYTES:
            logger.warning("frame %s exceeds size limit", frame.name)
            return None
        return frame.read_bytes()
    except OSError as exc:
        logger.warning("cannot read frame: %s", type(exc).__name__)
        return None


async def vlm_candidates(
    observation: Observation,
    query: TargetQuery,
) -> list[Candidate]:
    """At most one candidate, from a model reading the captured frame."""
    frame = observation.frame
    if frame is None or not llm.available() or not query.vlm_hint:
        return []

    image = _read_frame(frame.path)
    if image is None:
        return []

    prompt = (
        f"Image size: {frame.width}x{frame.height} pixels.\n"
        f"Find: {query.vlm_hint}"
    )
    result = await llm.complete(system=_SYSTEM, prompt=prompt, image=image)
    if not result.ok:
        logger.info("vision grounding unavailable: %s", result.error)
        return []

    payload = parse_json_object(result.text)
    if not payload or not payload.get("found"):
        return []

    try:
        raw = TargetBounds(
            x=int(payload["x"]),
            y=int(payload["y"]),
            width=int(payload["width"]),
            height=int(payload["height"]),
        )
    except (KeyError, TypeError, ValueError):
        logger.info("vision grounding returned unusable bounds")
        return []

    if raw.width <= 0 or raw.height <= 0:
        return []
    # A box outside the image means the model guessed rather than looked.
    if raw.x < 0 or raw.y < 0 or raw.x + raw.width > frame.width or raw.y + raw.height > frame.height:
        logger.info("vision grounding returned out-of-frame bounds")
        return []

    bounds = screenshot_to_logical_global(raw, frame)
    return [
        Candidate(
            source="vlm",
            role=query.roles[0] if query.roles else "",
            label=str(payload.get("label", "")).strip(),
            bounds=bounds,
            # A vision hit gets role and text credit — it was asked for exactly this
            # control — minus a penalty so Accessibility always outranks it.
            evidence=[
                Evidence.ROLE_MATCH,
                Evidence.TEXT_MATCH,
                Evidence.VLM_SOURCE,
                Evidence.ENABLED,
            ],
        )
    ]
