"""Rule-based tutoring intent normalization (no network)."""

from __future__ import annotations

from app.ai.scenarios import is_google_search_demo
from app.ai.tutor.models import TutorTurnResult

_LEGACY_GOOGLE_GOALS = frozenset(
    {
        "teach me how to search google",
        "show me how to search google",
    }
)

_VAGUE_REQUESTS = frozenset(
    {
        "help",
        "help me",
        "hi",
        "hello",
        "hey",
        "?",
        "what",
        "what can you do",
        "idk",
        "i don't know",
    }
)


def _is_google_search_intent(text: str) -> bool:
    lowered = text.lower()
    if is_google_search_demo(text):
        return True
    if lowered == "use google to find information":
        return True
    if "use google" in lowered and "information" in lowered:
        return True
    if "google" in lowered and "find" in lowered and "information" in lowered:
        return True
    if "google" in lowered and "search" in lowered:
        return True
    if "search" in lowered and "google" in lowered:
        return True
    if "how do i google" in lowered:
        return True
    if "google" in lowered and any(w in lowered for w in ("something", "anything", "query")):
        return True
    if "search google" in lowered or "google search" in lowered:
        return True
    if "show me how to search" in lowered and "google" not in lowered:
        return False
    return False


def _is_irctc_intent(text: str) -> bool:
    lowered = text.lower()
    if "irctc" in lowered:
        return True
    return "train" in lowered and any(w in lowered for w in ("book", "ticket", "reserve"))


def normalize_heuristic(user_request: str) -> TutorTurnResult:
    raw = (user_request or "").strip()
    lowered = raw.lower()

    if not raw:
        return TutorTurnResult(
            response="What would you like help learning on your computer?",
            goal=None,
            needs_clarification=True,
        )

    if lowered in _VAGUE_REQUESTS or (len(lowered) < 4 and "?" in lowered):
        return TutorTurnResult(
            response=(
                "I'm here to walk you through tasks step by step. "
                "What would you like to learn—for example, searching on Google?"
            ),
            goal=None,
            needs_clarification=True,
        )

    if lowered in _LEGACY_GOOGLE_GOALS:
        return TutorTurnResult(
            response="Sure — I'll guide you through it step by step.",
            goal=raw,
            scenario_id="google_search",
        )

    if _is_google_search_intent(raw):
        return TutorTurnResult(
            response="Sure thing! I'll walk you through it step by step.",
            goal="Search for something using Google",
            scenario_id="google_search",
        )

    if _is_irctc_intent(raw):
        return TutorTurnResult(
            response="I can guide you through booking a train ticket.",
            goal="Book a train ticket on IRCTC",
            scenario_id="irctc_train_booking",
        )

    return TutorTurnResult(
        response="Got it — I'll walk you through it step by step.",
        goal=raw,
        scenario_id=None,
    )
