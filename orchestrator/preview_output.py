"""Format preview-mode CLI output."""

from __future__ import annotations

import sys
from typing import Any

from state.models import RunConfig
from state.schema import get_tasks, preview_edits_from_state


def format_preview_report(result: dict[str, Any], goal: str, config: RunConfig) -> str:
    lines: list[str] = [
        "Preview mode (no files written)",
        f"Goal: {goal}",
        f"Provider: {config.llm_provider_name}",
        "",
    ]

    if result.get("bootstrap_required"):
        lines.extend(
            [
                "Bootstrap required (not an implementation result):",
                f"  {result.get('planning_report') or '(no report)'}",
                "",
                "Generated tasks:",
                "  (none — planning halted)",
                "",
                "Proposed file edits:",
                "  (none)",
            ]
        )
        return "\n".join(lines)

    lines.append("Generated tasks:")
    tasks = get_tasks(result)
    if not tasks:
        lines.append("  (none)")
    for task in tasks:
        lines.append(f"  - {task.id}: {task.title}")
        lines.append(f"    {task.description}")

    lines.append("")
    lines.append("Proposed file edits:")
    preview_edits = preview_edits_from_state(result)
    if not preview_edits:
        lines.append("  (none)")
    for item in preview_edits:
        status = "OK" if item.valid else "FAILED"
        lines.append(f"  - {item.path}")
        lines.append(f"    size: {item.size_bytes} bytes")
        lines.append(f"    sandbox: {status}")
        if item.error:
            lines.append(f"    reason: {item.error}")

    if result.get("implement_error"):
        lines.append("")
        lines.append(f"Implement error: {result['implement_error']}")

    return "\n".join(lines)


def print_preview_report(result: dict[str, Any], goal: str, config: RunConfig) -> int:
    print(format_preview_report(result, goal, config))
    if result.get("bootstrap_required"):
        return 2
    if result.get("error"):
        print(f"Error: {result['error']}", file=sys.stderr)
        return 1
    return 0
