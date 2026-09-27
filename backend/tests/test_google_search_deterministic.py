import pytest

from app.ai.deterministic.google_search import GoogleSearchVerifier
from app.ai.scenarios import GOOGLE_SEARCH_SCENARIO, is_google_search_demo
from app.schemas.common import VerificationRequest


def test_is_google_search_demo_goal():
    assert is_google_search_demo("Show me how to search Google")
    assert not is_google_search_demo("Build a desktop overlay")


@pytest.mark.asyncio
async def test_verifier_step1_requires_interaction():
    verifier = GoogleSearchVerifier()
    failed = await verifier.verify(
        VerificationRequest(
            step_id="step-1",
            context={"events": [], "scenario": GOOGLE_SEARCH_SCENARIO},
        ),
        understanding=None,
    )
    assert failed.status.value == "failed"

    passed = await verifier.verify(
        VerificationRequest(
            step_id="step-1",
            context={
                "scenario": GOOGLE_SEARCH_SCENARIO,
                "events": [{"step_id": "step-1", "type": "click", "payload": {}}],
            },
        ),
        understanding=None,
    )
    assert passed.status.value == "passed"


@pytest.mark.asyncio
async def test_verifier_step2_rejects_click_without_submit():
    verifier = GoogleSearchVerifier()
    failed = await verifier.verify(
        VerificationRequest(
            step_id="step-2",
            context={
                "scenario": GOOGLE_SEARCH_SCENARIO,
                "events": [{"step_id": "step-2", "type": "click", "payload": {}}],
            },
        ),
        understanding=None,
    )
    assert failed.status.value == "failed"
