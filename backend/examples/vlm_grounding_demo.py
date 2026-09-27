#!/usr/bin/env python3
"""Manual demo: screenshot → mock VLM → grounding → GuidanceInstruction.

Run from repo root:
  cd backend && python examples/vlm_grounding_demo.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from PIL import Image

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.ai.deterministic.google_search import GoogleSearchGuidanceGenerator, google_search_steps
from app.ai.grounding import SemanticTargetGrounding
from app.ai.vision.providers.mock import MockVisionLanguageModel
from app.ai.vision.vlm_understanding import VlmScreenUnderstanding
from app.schemas.common import GuidanceAction


async def main() -> None:
    out = BACKEND_ROOT / "examples" / "_demo_screen.png"
    Image.new("RGB", (800, 600), (255, 255, 255)).save(out)

    vlm = VlmScreenUnderstanding(vlm=MockVisionLanguageModel())
    step = google_search_steps()[0]
    understanding = await vlm.analyze_frame(
        str(out),
        {
            "goal": "Teach me how to search Google",
            "step_id": step.id,
            "step_title": step.title,
            "step_description": step.description,
        },
    )
    print("VLM elements:", understanding.get("elements"))

    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    print("Grounded target:", grounded.bounds, grounded.description)

    guide = await GoogleSearchGuidanceGenerator().generate_guidance(step, understanding, grounded)
    print("GuidanceInstruction:", guide.model_dump(mode="json"))


if __name__ == "__main__":
    asyncio.run(main())
