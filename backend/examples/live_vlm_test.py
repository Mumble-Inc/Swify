#!/usr/bin/env python3
"""Live VLM debugger: screenshot → VLM → grounding → GuidanceInstruction.

Usage (from backend/):

    python examples/live_vlm_test.py \\
        --image /absolute/path/to/screenshot.png \\
        --goal "Teach me how to search Google"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = BACKEND_ROOT / "examples"
for path in (BACKEND_ROOT, EXAMPLES_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from live_vlm_harness import (  # noqa: E402
    HarnessError,
    format_human_report,
    run_live_vlm_harness,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Debug Swify VLM screen understanding.")
    parser.add_argument("--image", required=True, help="Absolute or relative path to screenshot")
    parser.add_argument("--goal", required=True, help="User tutoring goal")
    parser.add_argument("--step-title", default=None, help="Override step title for VLM context")
    parser.add_argument(
        "--step-description",
        default=None,
        help="Override step description for VLM context",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON only")
    return parser.parse_args()


async def _main() -> int:
    args = _parse_args()
    try:
        result = await run_live_vlm_harness(
            image=args.image,
            goal=args.goal,
            step_title=args.step_title,
            step_description=args.step_description,
        )
    except HarnessError as exc:
        payload = {"error": exc.code, "message": exc.message}
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result.to_json_dict(), indent=2))
    else:
        print(format_human_report(result))

    if result.warnings or not result.vlm_elements:
        return 2
    if result.grounded_target is None or result.grounded_target.bounds is None:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
