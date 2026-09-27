"""OpenRouter vision-language model provider."""

from __future__ import annotations

import base64
import logging

import httpx

from app.ai.vision.elements import DetectedUIElement
from app.ai.vision.vlm_parse import parse_vlm_elements
from app.ai.vision.vlm_prompt import build_vlm_system_prompt, build_vlm_user_prompt

logger = logging.getLogger(__name__)

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterVisionLanguageModel:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
        http_referer: str = "https://swify.local",
        app_title: str = "Swify Backend",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds
        self._http_referer = http_referer
        self._app_title = app_title

    async def analyze_screen(
        self,
        image: bytes,
        *,
        goal: str,
        step_title: str,
        step_description: str,
        image_width: int,
        image_height: int,
    ) -> list[DetectedUIElement]:
        if not image:
            return []
        b64 = base64.standard_b64encode(image).decode("ascii")
        user_prompt = build_vlm_user_prompt(
            goal=goal,
            step_title=step_title,
            step_description=step_description,
            image_width=image_width,
            image_height=image_height,
        )
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": build_vlm_system_prompt()},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        },
                    ],
                },
            ],
            "temperature": 0.1,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self._http_referer,
            "X-Title": self._app_title,
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(OPENROUTER_CHAT_URL, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            logger.warning("OpenRouter VLM request failed: %s", exc)
            return []

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            logger.warning("OpenRouter VLM unexpected response shape")
            return []

        if isinstance(content, list):
            text_parts = [part.get("text", "") for part in content if isinstance(part, dict)]
            content = "\n".join(text_parts)

        return parse_vlm_elements(
            str(content),
            image_width=image_width,
            image_height=image_height,
        )
