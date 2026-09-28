"""Extract JSON from a model response.

Models wrap JSON in prose or fences regardless of instructions, so parsing has to be
tolerant of the wrapper while remaining strict about the contents.
"""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"```(?:json)?\s*(.+?)\s*```", re.DOTALL)


def parse_json_object(raw: str) -> dict[str, Any] | None:
    """First JSON object in `raw`, or None."""
    if not raw:
        return None

    for candidate in _candidates(raw):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _candidates(raw: str) -> list[str]:
    out = [raw.strip()]
    for match in _FENCE.finditer(raw):
        out.append(match.group(1).strip())
    # Balanced-brace scan: handles a JSON object embedded in surrounding prose.
    start = raw.find("{")
    if start >= 0:
        depth = 0
        in_string = False
        escaped = False
        for i in range(start, len(raw)):
            ch = raw[i]
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    out.append(raw[start : i + 1])
                    break
    return out
