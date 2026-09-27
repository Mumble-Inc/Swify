"""Repository inventory for mission planning."""

from __future__ import annotations

from pathlib import Path

from tools.path_policy import WRITABLE_PREFIXES, normalize_relative_path


def collect_writable_inventory(repo_root: Path, *, max_files: int = 400) -> list[str]:
    root = repo_root.resolve()
    paths: list[str] = []
    for prefix in WRITABLE_PREFIXES:
        area = root / prefix.rstrip("/")
        if area.is_dir():
            paths.append(prefix)
    count = 0
    for prefix in WRITABLE_PREFIXES:
        base = root / prefix.rstrip("/")
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if count >= max_files:
                break
            if path.is_dir():
                if path.name in {".venv", "__pycache__", "node_modules", ".pytest_cache"}:
                    continue
                rel = normalize_relative_path(str(path.relative_to(root))) + "/"
                paths.append(rel)
            else:
                rel = normalize_relative_path(str(path.relative_to(root)))
                paths.append(rel)
            count += 1
    return sorted(set(paths))


def inventory_context_block(repo_root: Path) -> str:
    items = collect_writable_inventory(repo_root)
    lines = ["## Writable repository inventory (paths must exist or be new files under these trees)"]
    for item in items[:350]:
        lines.append(f"- {item}")
    if len(items) > 350:
        lines.append(f"- ... ({len(items) - 350} more paths omitted)")
    return "\n".join(lines)
