"""Post-mission path policy enforcement on git diffs."""

from __future__ import annotations

import re
from pathlib import Path

from tools.path_policy import (
    PROTECTED_PREFIXES,
    WRITABLE_PREFIXES,
    normalize_relative_path,
)


_DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$", re.MULTILINE)
_NAME_STATUS_RE = re.compile(r"^[AMD]\s+(.+)$", re.MULTILINE)


def paths_from_diff(diff_text: str) -> set[str]:
    paths: set[str] = set()
    for match in _DIFF_FILE_RE.finditer(diff_text):
        paths.add(match.group(2))
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            paths.add(line[6:])
        if line.startswith("--- a/"):
            paths.add(line[6:])
    return {p for p in paths if p and p != "/dev/null"}


def paths_from_status_lists(changed: dict[str, list[str]]) -> set[str]:
    out: set[str] = set()
    for key in ("added", "modified", "deleted"):
        out.update(changed.get(key) or [])
    return out


def validate_mission_paths(paths: set[str]) -> list[str]:
    violations: list[str] = []
    for raw in sorted(paths):
        normalized = normalize_relative_path(raw)
        if not normalized:
            continue
        if _is_repo_root_file(normalized):
            violations.append(f"repository-root file: {raw}")
            continue
        if normalized.startswith(".git") or "/.git/" in f"/{normalized}/":
            violations.append(f"protected .git path: {raw}")
            continue
        if normalized == ".env" or normalized.startswith(".env."):
            violations.append(f"protected env file: {raw}")
            continue
        for prefix in PROTECTED_PREFIXES:
            if normalized.startswith(prefix) or normalized == prefix.rstrip("/"):
                violations.append(f"protected prefix {prefix}: {raw}")
                continue
        if not any(normalized.startswith(p) for p in WRITABLE_PREFIXES):
            violations.append(f"outside writable areas {WRITABLE_PREFIXES}: {raw}")
    return violations


def _is_repo_root_file(normalized: str) -> bool:
    return "/" not in normalized and normalized not in {"backend", "shared", "docs", "apps", "orchestrator"}
