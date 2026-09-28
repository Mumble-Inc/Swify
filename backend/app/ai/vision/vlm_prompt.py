"""Prompt templates for VLM screen analysis."""

from __future__ import annotations


def build_vlm_system_prompt() -> str:
    return (
        "You are a UI analysis assistant for a screen tutoring product. "
        "Respond with JSON only. Do not include markdown or commentary."
    )


def build_vlm_user_prompt(
    *,
    goal: str,
    step_title: str,
    step_description: str,
    image_width: int,
    image_height: int,
) -> str:
    return f"""Analyze the supplied screenshot.

Screenshot dimensions: {image_width} pixels wide by {image_height} pixels tall.
Use these exact dimensions for bounding boxes (origin top-left, x/y/width/height in pixels).

User goal: {goal}
Current step title: {step_title}
Current step description: {step_description}

Identify visible interactive UI elements on the screenshot only.
Do not invent elements that are not visible.
Prioritize elements relevant to the user's goal and current step.

Return JSON only, with this exact shape:
{{
  "page": {{
    "visible_site_or_url_hint": "hostname or page title you can read, or empty",
    "is_google_search_homepage": false,
    "summary": "one sentence describing what is on screen"
  }},
  "elements": [
    {{
      "role": "address_bar|search_box|text_field|button|link|checkbox|dropdown|tab|icon|text|unknown",
      "description": "short human-readable summary",
      "text": "visible label or placeholder text if any",
      "bounds": {{ "x": 0, "y": 0, "width": 1, "height": 1 }},
      "confidence": 0.0
    }}
  ]
}}

Rules:
- bounds must fit inside the screenshot ({image_width}x{image_height})
- confidence between 0 and 1
- include only elements you can see
- set is_google_search_homepage true only when the Google search homepage (main search field) is visible
- for Safari/Chrome, use role address_bar for the top URL/search field (e.g. \"Search or enter website name\")
- describe what you actually see; do not assume Google is open
- return {{ "elements": [] }} if nothing relevant is visible"""
