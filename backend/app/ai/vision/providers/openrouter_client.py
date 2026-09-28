"""Single-model OpenRouter chat/completions call for VLM."""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass

import httpx

from app.ai.vision.elements import DetectedUIElement
from app.ai.vision.providers.openrouter_errors import format_openrouter_http_error
from app.ai.vision.vlm_parse import parse_vlm_analysis
from app.ai.vision.vlm_prompt import build_vlm_system_prompt, build_vlm_user_prompt

logger = logging.getLogger(__name__)

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


def image_media_type(image: bytes) -> str:
    if image.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image.startswith(b"GIF87a") or image.startswith(b"GIF89a"):
        return "image/gif"
    if image[:4] == b"RIFF" and len(image) > 12 and image[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def build_chat_payload(
    model: str,
    image: bytes,
    *,
    goal: str,
    step_title: str,
    step_description: str,
    image_width: int,
    image_height: int,
) -> dict:
    b64 = base64.standard_b64encode(image).decode("ascii")
    media_type = image_media_type(image)
    user_prompt = build_vlm_user_prompt(
        goal=goal,
        step_title=step_title,
        step_description=step_description,
        image_width=image_width,
        image_height=image_height,
    )
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": build_vlm_system_prompt()},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{media_type};base64,{b64}"},
                    },
                ],
            },
        ],
        "temperature": 0.1,
    }


@dataclass
class SingleModelResult:
    model: str
    elements: list[DetectedUIElement]
    page: dict | None = None
    http_status: int | None = None
    error_reason: str = ""
    success: bool = False


async def call_openrouter_vlm(
    *,
    api_key: str,
    model: str,
    image: bytes,
    goal: str,
    step_title: str,
    step_description: str,
    image_width: int,
    image_height: int,
    timeout_seconds: float,
    http_referer: str,
    app_title: str,
    client: httpx.AsyncClient | None = None,
) -> SingleModelResult:
    if not image:
        return SingleModelResult(model=model, elements=[], error_reason="empty_image")

    payload = build_chat_payload(
        model,
        image,
        goal=goal,
        step_title=step_title,
        step_description=step_description,
        image_width=image_width,
        image_height=image_height,
    )
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": http_referer,
        "X-Title": app_title,
    }

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=timeout_seconds)

    try:
        response = await client.post(OPENROUTER_CHAT_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        body = exc.response.text
        return SingleModelResult(
            model=model,
            elements=[],
            http_status=status,
            error_reason=format_openrouter_http_error(status, model, body),
        )
    except Exception as exc:
        return SingleModelResult(
            model=model,
            elements=[],
            error_reason=f"request failed: {exc}",
        )
    finally:
        if owns_client:
            await client.aclose()

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return SingleModelResult(
            model=model,
            elements=[],
            error_reason="unexpected response shape",
        )

    if isinstance(content, list):
        text_parts = [part.get("text", "") for part in content if isinstance(part, dict)]
        content = "\n".join(text_parts)

    page, elements = parse_vlm_analysis(
        str(content),
        image_width=image_width,
        image_height=image_height,
    )
    if not elements:
        return SingleModelResult(
            model=model,
            elements=[],
            page=page,
            error_reason="parsed zero UI elements",
        )
    return SingleModelResult(model=model, elements=elements, page=page, success=True)
