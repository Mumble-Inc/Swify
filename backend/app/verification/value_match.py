"""Compare requested values to observed text without calling a model."""

from __future__ import annotations

import re

from app.domain.plan import ValueMatchMode

_STOP = frozenset({"the", "for", "and", "a", "an", "to", "in", "on", "with"})


def normalize(text: str) -> str:
    lowered = text.strip().lower()
    lowered = re.sub(r"[^\w\s]", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def _tokens(text: str) -> set[str]:
    raw = re.findall(r"[a-z0-9]+", normalize(text))
    out: set[str] = set()
    for token in raw:
        if len(token) <= 2 and not token.isdigit():
            continue
        stem = token[:-1] if len(token) > 4 and token.endswith("s") else token
        out.add(stem)
    return out


def value_matches(expected: str, observed: str, mode: ValueMatchMode) -> bool:
    """Whether `observed` satisfies the step's requested value."""
    if mode == ValueMatchMode.UNCONSTRAINED:
        return bool(observed.strip())

    if not expected.strip() or not observed.strip():
        return False

    if mode == ValueMatchMode.EXACT:
        return normalize(expected) == normalize(observed)

    # Semantic: same intent, not necessarily identical wording.
    if normalize(expected) == normalize(observed):
        return True
    expected_tokens = _tokens(expected) - _STOP
    observed_tokens = _tokens(observed) - _STOP
    if not expected_tokens:
        return normalize(expected) in normalize(observed)
    if expected_tokens <= observed_tokens:
        return True
    overlap = expected_tokens & observed_tokens
    return len(overlap) / len(expected_tokens) >= 0.85


def clearly_differs(expected: str, observed: str) -> bool:
    """True when both strings are non-empty and semantic match fails."""
    if not expected.strip() or not observed.strip():
        return False
    return not value_matches(expected, observed, ValueMatchMode.SEMANTIC)
