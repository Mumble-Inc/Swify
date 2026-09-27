"""Writable vs protected path rules for repository edits."""

from __future__ import annotations

from pathlib import Path

WRITABLE_PREFIXES = (
    "backend/",
    "shared/",
    "docs/",
)

PROTECTED_PREFIXES = (
    "apps/",
    "orchestrator/",
)

READ_ONLY_PREFIXES = (
    "orchestrator/",
    "orchestrator",
    "apps/",
)

PROTECTED_DIR_PARTS = {".git"}
PROTECTED_FILE_NAMES = {".env"}

# Build outputs and dependency trees must never appear in planner related_paths.
FORBIDDEN_RELATED_PATH_SEGMENTS = frozenset({"dist", "node_modules", "target"})

WRITABLE_AREA_ROOTS = frozenset({"backend", "shared", "docs"})


def normalize_relative_path(relative_path: str) -> str:
    return relative_path.strip().replace("\\", "/").lstrip("/")


def is_protected_product_path(normalized: str) -> bool:
    if normalized in READ_ONLY_PREFIXES:
        return True
    return any(normalized.startswith(prefix) for prefix in PROTECTED_PREFIXES)


def assert_writable_file_edit_path(relative_path: str) -> str:
    """Validate a file edit path against writable allowlist and protected paths."""
    normalized = normalize_relative_path(relative_path)
    if not normalized:
        raise ValueError("File path must not be empty")
    if normalized.endswith("/"):
        raise ValueError(f"File path must not be a directory path: {relative_path}")
    if ".." in Path(normalized).parts:
        raise ValueError(f"Path traversal not allowed: {relative_path}")

    _assert_not_protected_relative(normalized)
    _assert_writable_product_path(normalized)
    return normalized


def assert_writable_related_path(relative_path: str) -> str:
    """Validate planner task related_paths (directories/files) for product areas only."""
    normalized = normalize_relative_path(relative_path).rstrip("/")
    if not normalized:
        raise ValueError("related_paths entry must not be empty")
    if ".." in Path(normalized).parts:
        raise ValueError(f"Path traversal not allowed: {relative_path}")

    _assert_not_protected_relative(normalized)
    _assert_not_build_or_dependency_path(normalized)
    _assert_writable_product_path(normalized, allow_area_roots=True)
    return normalized


def assert_intentional_related_path(relative_path: str, repo_root: Path) -> str:
    """Validate related_paths against policy and an on-disk path in the inspected repo."""
    normalized = assert_writable_related_path(relative_path)
    resolved_root = repo_root.resolve()
    candidate = (resolved_root / normalized).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        raise ValueError(f"Path traversal not allowed: {relative_path}") from None
    if not candidate.exists():
        raise ValueError(
            "related_paths must match an existing repository path "
            f"(use exact paths from the inventory, e.g. backend/app/...): {normalized}"
        )
    return normalized


def related_path_is_under_backend(related_paths: list[str]) -> bool:
    for raw in related_paths:
        normalized = normalize_relative_path(raw).rstrip("/")
        if normalized == "backend" or normalized.startswith("backend/"):
            return True
    return False


def _assert_not_build_or_dependency_path(normalized: str) -> None:
    for part in Path(normalized).parts:
        if part in FORBIDDEN_RELATED_PATH_SEGMENTS:
            raise ValueError(
                "related_paths must not reference build or dependency directories "
                f"({part}/): {normalized}"
            )


def _assert_not_protected_relative(normalized: str) -> None:
    parts = Path(normalized).parts
    if parts and parts[0] in PROTECTED_DIR_PARTS:
        raise ValueError(f"Protected path: {normalized}")
    if any(part in PROTECTED_DIR_PARTS for part in parts):
        raise ValueError(f"Protected path: {normalized}")
    basename = parts[-1] if parts else normalized
    if basename in PROTECTED_FILE_NAMES or basename.startswith(".env."):
        raise ValueError(f"Protected file: {normalized}")
    if is_protected_product_path(normalized):
        raise ValueError(
            f"Protected path (orchestrator and apps/ are not writable by this orchestrator): "
            f"{normalized}"
        )


def _assert_writable_product_path(normalized: str, *, allow_area_roots: bool = False) -> None:
    if allow_area_roots and normalized in WRITABLE_AREA_ROOTS:
        return

    if "/" not in normalized:
        raise ValueError(
            f"Protected path (repository-root files are not writable by default): {normalized}"
        )

    if not any(normalized.startswith(prefix) for prefix in WRITABLE_PREFIXES):
        if allow_area_roots and normalized.split("/")[0] in WRITABLE_AREA_ROOTS:
            return
        raise ValueError(
            f"Path is outside writable backend/AI areas {WRITABLE_PREFIXES}: {normalized}"
        )


def diff_touches_protected_path(diff_text: str) -> list[str]:
    """Return protected paths mentioned in a unified diff (+++ b/path headers)."""
    protected: list[str] = []
    for line in diff_text.splitlines():
        if not line.startswith("+++ "):
            continue
        path = line[4:].strip()
        if path == "/dev/null":
            continue
        if path.startswith("b/"):
            path = path[2:]
        normalized = normalize_relative_path(path)
        try:
            assert_writable_file_edit_path(normalized)
        except ValueError:
            protected.append(normalized)
    return protected
