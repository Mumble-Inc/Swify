"""Goal and task scope for backend + AI orchestrator runs."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from state.models import Task
from tools.path_policy import is_protected_product_path, normalize_relative_path

FRONTEND_GOAL_MARKERS = (
    "apps/desktop",
    "desktop overlay",
    "desktop app",
    "desktop ui",
    "desktop frontend",
    "tauri",
    "react overlay",
    "overlay prototype",
)

# "frontend" alone is noisy; match stronger frontend-work phrases.
FRONTEND_STANDALONE_MARKERS = (
    "desktop frontend",
    "the frontend",
    "modify frontend",
    "build frontend",
    "implement frontend",
    "tauri desktop frontend",
)

ORCHESTRATOR_GOAL_MARKERS = (
    "orchestrator/",
    "modify orchestrator",
    "change orchestrator",
    "implement the orchestrator",
    "implement orchestrator",
    "update orchestrator",
    "langgraph orchestrator",
    "swify-orchestrator",
)

APPS_GOAL_MARKERS = (
    "modify apps",
    "under apps",
    "build apps/",
    "implement apps/",
)

_NEGATION = (
    r"(?:do\s+not|don't|don\u2019t|never|must\s+not|cannot|can't|should\s+not|won't)"
)
_CONSTRAINT_VERBS = r"(?:modify|touch|change|update|edit|alter)"
_PROTECTED_MENTION = (
    r"(?:"
    r"orchestrator/?|"
    r"apps/?|"
    r"apps/desktop/?|"
    r"(?:the\s+)?frontend|"
    r"repository[- ]root(?:\s+files)?|"
    r"root\s+files"
    r")"
)


class ScopeDecision(BaseModel):
    allowed: bool
    blocker_message: str | None = None
    suggested_manual_steps: list[str] = Field(default_factory=list)


def _is_negated_protection_sentence(sentence: str) -> bool:
    """True when the sentence is a safety constraint, not requested work."""
    lower = sentence.lower()
    if not re.search(_NEGATION, lower):
        return False
    if not re.search(_CONSTRAINT_VERBS, lower):
        return False
    return bool(re.search(_PROTECTED_MENTION, lower))


# Common list markers in pasted UI / rich-text goals.
_LIST_MARKER_CHARS = "-*•‣▪◦·\u2013\u2014\u2212"
_INVISIBLE_FORMAT_CHARS_RE = re.compile(r"[\u200b-\u200d\u2060\ufeff\u00ad]")
_LIST_ITEM_RE = re.compile(rf"^\s*(?:[{_LIST_MARKER_CHARS}]|\d+\.)\s*(.+)\s*$")


def _normalize_scope_line(line: str) -> str:
    """Strip invisible format characters (e.g. U+2060 word joiner) from pasted UI text."""
    return _INVISIBLE_FORMAT_CHARS_RE.sub("", line)


def _list_item_body(line: str) -> str | None:
    normalized = _normalize_scope_line(line)
    match = _LIST_ITEM_RE.match(normalized)
    if not match:
        return None
    return match.group(1).strip()


def _is_list_item_line(line: str) -> bool:
    return _list_item_body(line) is not None


def _is_constraint_list_header(line: str) -> bool:
    """e.g. 'Do not modify:' introducing a bullet list of forbidden paths."""
    stripped = line.strip()
    lower = stripped.lower()
    if not stripped.endswith(":"):
        return False
    if not re.search(_NEGATION, lower):
        return False
    if not re.search(_CONSTRAINT_VERBS, lower):
        return False
    # Same-line forbidden path → handled as a full negated sentence, not a list header.
    return not _is_negated_protection_sentence(stripped)


def _is_protected_path_list_item(content: str) -> bool:
    text = _normalize_scope_line(content).strip().lower().rstrip(".,;")
    if not text:
        return False
    return bool(
        re.fullmatch(
            r"(?:"
            r"apps/?|"
            r"apps/desktop/?|"
            r"orchestrator/?|"
            r"repository[- ]root(?:\s+files)?|"
            r"root\s+files"
            r")",
            text,
        )
    )


def _is_exclusion_list_line(line: str) -> bool:
    """Line under a 'Do not modify:' header — any list marker line or bare forbidden path."""
    if _list_item_body(line) is not None:
        return True
    stripped = _normalize_scope_line(line).strip()
    return _is_protected_path_list_item(stripped)


def _text_for_scope_classification(goal: str) -> str:
    """Remove negated safety constraints so forbidden paths are not treated as work targets."""
    kept_lines: list[str] = []
    in_constraint_list = False

    for line in goal.splitlines():
        stripped = line.strip()
        if not stripped:
            # Blank lines may appear between a list header and bullets; do not end the list.
            continue

        if _is_negated_protection_sentence(stripped):
            in_constraint_list = stripped.rstrip().endswith(":")
            continue

        if _is_constraint_list_header(stripped):
            in_constraint_list = True
            continue

        if in_constraint_list:
            if _is_exclusion_list_line(line):
                continue
            in_constraint_list = False

        kept_lines.append(stripped)

    joined = " ".join(kept_lines)
    parts = re.split(r"(?<=[.!?])\s+", joined)
    kept = [part for part in parts if part.strip() and not _is_negated_protection_sentence(part)]
    return re.sub(r"\s+", " ", " ".join(kept)).strip()


def _requests_orchestrator_work(lowered: str) -> bool:
    for marker in ORCHESTRATOR_GOAL_MARKERS:
        if marker in lowered:
            return True
    return bool(
        re.search(
            r"\b(?:build|implement|modify|add|create|update|change|extend)\b[^.\n]{0,60}\borchestrator\b",
            lowered,
        )
    )


def evaluate_goal_scope(goal: str) -> ScopeDecision:
    lowered = _text_for_scope_classification(goal).lower()

    if _requests_orchestrator_work(lowered):
        return ScopeDecision(
            allowed=False,
            blocker_message=(
                "This orchestrator cannot modify `orchestrator/` (protected). "
                "Implement orchestrator changes manually."
            ),
            suggested_manual_steps=[
                "Edit files under orchestrator/ directly in the IDE.",
                "Run `pytest` in orchestrator/ to verify.",
            ],
        )

    for marker in FRONTEND_GOAL_MARKERS:
        if marker in lowered:
            return ScopeDecision(
                allowed=False,
                blocker_message=(
                    "Desktop/frontend work is owned separately and must not be modified by this "
                    "orchestrator (`apps/` is protected)."
                ),
                suggested_manual_steps=[
                    "Use the apps/desktop/ workstream for UI and overlay changes.",
                    "Coordinate API contracts via backend/ and shared/ only.",
                ],
            )

    for marker in FRONTEND_STANDALONE_MARKERS:
        if marker in lowered:
            return ScopeDecision(
                allowed=False,
                blocker_message=(
                    "Desktop/frontend work is owned separately and must not be modified by this "
                    "orchestrator (`apps/` is protected)."
                ),
                suggested_manual_steps=[
                    "Use the apps/desktop/ workstream for UI and overlay changes.",
                    "Coordinate API contracts via backend/ and shared/ only.",
                ],
            )

    if "apps/" in lowered or "apps/desktop" in lowered:
        for marker in APPS_GOAL_MARKERS:
            if marker in lowered:
                return _apps_blocked()
        if re.search(r"(?i)\b(?:modify|build|implement|change|update|extend)\b", lowered) and (
            "apps/" in lowered or "apps/desktop" in lowered
        ):
            return _apps_blocked()

    return ScopeDecision(allowed=True)


def _apps_blocked() -> ScopeDecision:
    return ScopeDecision(
        allowed=False,
        blocker_message="Goals targeting `apps/` are out of scope for the backend/AI orchestrator.",
        suggested_manual_steps=["Limit autonomous runs to backend/, shared/, and docs/."],
    )


def validate_task_related_paths_scope(task: Task) -> None:
    for path in task.related_paths:
        normalized = normalize_relative_path(path).rstrip("/")
        if is_protected_product_path(normalized):
            raise ValueError(
                f"Task {task.id} related_paths must not include protected paths (apps/, orchestrator/): "
                f"{path}"
            )
