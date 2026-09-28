"""nav-open-address verification contract."""

import pytest

from app.ai.deterministic.google_search import (
    NAV_OPEN_ADDRESS,
    GoogleSearchVerifier,
    _nav_open_address_satisfied,
)
from app.ai.scenarios import GOOGLE_SEARCH_SCENARIO
from app.schemas.common import VerificationRequest


def test_nav_open_address_contract_focus_or_click():
    ok, evidence = _nav_open_address_satisfied(
        [{"step_id": NAV_OPEN_ADDRESS, "type": "click", "payload": {}}],
        {},
    )
    assert ok is True
    assert "user_action_event" in evidence

    ok2, evidence2 = _nav_open_address_satisfied([], {"address_bar_focused": True})
    assert ok2 is True
    assert "accessibility_focus" in evidence2

    ok3, _ = _nav_open_address_satisfied([], {})
    assert ok3 is False


@pytest.mark.asyncio
async def test_verifier_nav_open_passes_on_accessibility_focus():
    verifier = GoogleSearchVerifier()
    result = await verifier.verify(
        VerificationRequest(
            step_id=NAV_OPEN_ADDRESS,
            context={
                "scenario": GOOGLE_SEARCH_SCENARIO,
                "events": [],
                "address_bar_focused": True,
            },
        ),
        understanding=None,
    )
    assert result.status.value == "passed"
    assert result.details.get("evidence")


@pytest.mark.asyncio
async def test_verifier_nav_open_fails_without_signal():
    verifier = GoogleSearchVerifier()
    result = await verifier.verify(
        VerificationRequest(
            step_id=NAV_OPEN_ADDRESS,
            context={"scenario": GOOGLE_SEARCH_SCENARIO, "events": []},
        ),
        understanding=None,
    )
    assert result.status.value == "failed"
