"""Resilient OpenRouter free-model rotation (mocked HTTP)."""

import json
import logging
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.ai.vision.elements import DetectedUIElement, ElementBounds, UIRole
from app.ai.vision.providers.openrouter_catalog import (
    clear_openrouter_catalog_cache,
    filter_free_vision_models,
    is_free_vision_model,
    order_free_vision_model_ids,
    resolve_vlm_model_candidates,
)
from app.ai.vision.providers.openrouter_errors import OpenRouterVlmExhaustedError
from app.ai.vision.providers.openrouter import OpenRouterVisionLanguageModel

VALID_BODY = json.dumps(
    {
        "elements": [
            {
                "role": "search_box",
                "description": "search",
                "text": "Search",
                "bounds": {"x": 80, "y": 80, "width": 120, "height": 28},
                "confidence": 0.9,
            }
        ]
    }
)


def _chat_response(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


def _http_error(status: int, text: str = "err") -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    response = httpx.Response(status, text=text, request=request)
    return httpx.HTTPStatusError(str(status), request=request, response=response)


@pytest.mark.asyncio
async def test_multiple_analyze_screen_preserves_full_trace():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        candidate_models=["model-a", "model-b"],
    )
    model.begin_vlm_attempt_trace()

    async def fake_call(**kwargs):
        if kwargs["model"] == "model-a":
            return type(
                "R",
                (),
                {
                    "model": "model-a",
                    "elements": [],
                    "http_status": 429,
                    "error_reason": "rate",
                    "success": False,
                },
            )()
        return type(
            "R",
            (),
            {
                "model": "model-b",
                "elements": [
                    DetectedUIElement(
                        role=UIRole.SEARCH_BOX,
                        description="x",
                        text="Search",
                        bounds=ElementBounds(x=80, y=80, width=120, height=28),
                        confidence=0.9,
                    )
                ],
                "http_status": None,
                "error_reason": "",
                "success": True,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
        await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    model.end_vlm_attempt_trace()

    assert len(model.attempt_log.attempts) == 4
    assert model.attempt_log.success_model == "model-b"
    lines = model.attempt_log.format_lines()
    assert sum(1 for line in lines if "429" in line) == 2


@pytest.mark.asyncio
async def test_analyze_screen_resets_trace_without_accumulate_session():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        candidate_models=["model-a", "model-b"],
    )

    async def fake_call(**kwargs):
        if kwargs["model"] == "model-a":
            return type(
                "R",
                (),
                {
                    "model": "model-a",
                    "elements": [],
                    "http_status": 429,
                    "error_reason": "rate",
                    "success": False,
                },
            )()
        return type(
            "R",
            (),
            {
                "model": "model-b",
                "elements": [
                    DetectedUIElement(
                        role=UIRole.SEARCH_BOX,
                        description="x",
                        text="Search",
                        bounds=ElementBounds(x=80, y=80, width=120, height=28),
                        confidence=0.9,
                    )
                ],
                "http_status": None,
                "error_reason": "",
                "success": True,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
        await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )

    assert len(model.attempt_log.attempts) == 2


@pytest.mark.asyncio
async def test_first_model_succeeds():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        candidate_models=["model-a"],
    )

    async def fake_call(**kwargs):
        return type(
            "R",
            (),
            {
                "model": kwargs["model"],
                "elements": [
                    DetectedUIElement(
                        role=UIRole.SEARCH_BOX,
                        description="x",
                        text="Search",
                        bounds=ElementBounds(x=80, y=80, width=120, height=28),
                        confidence=0.9,
                    )
                ],
                "http_status": None,
                "error_reason": "",
                "success": True,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        elements = await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    assert len(elements) == 1
    assert model.attempt_log.success_model == "model-a"


@pytest.mark.asyncio
async def test_429_then_second_succeeds():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        candidate_models=["model-a", "model-b"],
    )

    async def fake_call(**kwargs):
        if kwargs["model"] == "model-a":
            return type(
                "R",
                (),
                {
                    "model": "model-a",
                    "elements": [],
                    "http_status": 429,
                    "error_reason": "rate",
                    "success": False,
                },
            )()
        return type(
            "R",
            (),
            {
                "model": "model-b",
                "elements": [
                    DetectedUIElement(
                        role=UIRole.SEARCH_BOX,
                        description="x",
                        text="Search",
                        bounds=ElementBounds(x=80, y=80, width=120, height=28),
                        confidence=0.9,
                    )
                ],
                "http_status": None,
                "error_reason": "",
                "success": True,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        elements = await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    assert len(elements) == 1
    assert model.attempt_log.success_model == "model-b"
    assert len(model.attempt_log.attempts) == 2


@pytest.mark.asyncio
async def test_402_then_second_succeeds():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        candidate_models=["model-a", "model-b"],
    )

    async def fake_call(**kwargs):
        if kwargs["model"] == "model-a":
            return type(
                "R",
                (),
                {
                    "model": "model-a",
                    "elements": [],
                    "http_status": 402,
                    "error_reason": "pay",
                    "success": False,
                },
            )()
        return type(
            "R",
            (),
            {
                "model": "model-b",
                "elements": [
                    DetectedUIElement(
                        role=UIRole.SEARCH_BOX,
                        description="x",
                        text="Search",
                        bounds=ElementBounds(x=80, y=80, width=120, height=28),
                        confidence=0.9,
                    )
                ],
                "http_status": None,
                "error_reason": "",
                "success": True,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        elements = await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    assert elements
    assert model.attempt_log.success_model == "model-b"


@pytest.mark.asyncio
async def test_403_then_second_succeeds():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        candidate_models=["model-a", "model-b"],
    )

    async def fake_call(**kwargs):
        if kwargs["model"] == "model-a":
            return type(
                "R",
                (),
                {
                    "model": "model-a",
                    "elements": [],
                    "http_status": 403,
                    "error_reason": "forbidden",
                    "success": False,
                },
            )()
        return type(
            "R",
            (),
            {
                "model": "model-b",
                "elements": [
                    DetectedUIElement(
                        role=UIRole.SEARCH_BOX,
                        description="x",
                        text="Search",
                        bounds=ElementBounds(x=80, y=80, width=120, height=28),
                        confidence=0.9,
                    )
                ],
                "http_status": None,
                "error_reason": "",
                "success": True,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        elements = await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    assert elements


@pytest.mark.asyncio
async def test_all_models_fail_returns_empty_production():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        strict_http_errors=False,
        candidate_models=["model-a", "model-b"],
    )

    async def fake_call(**kwargs):
        return type(
            "R",
            (),
            {
                "model": kwargs["model"],
                "elements": [],
                "http_status": 429,
                "error_reason": "rate",
                "success": False,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        elements = await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    assert elements == []
    assert len(model.attempt_log.attempts) == 2


@pytest.mark.asyncio
async def test_strict_raises_when_exhausted():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        strict_http_errors=True,
        candidate_models=["model-a"],
    )

    async def fake_call(**kwargs):
        return type(
            "R",
            (),
            {
                "model": kwargs["model"],
                "elements": [],
                "http_status": 429,
                "error_reason": "rate",
                "success": False,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        with pytest.raises(OpenRouterVlmExhaustedError):
            await model.analyze_screen(
                b"\x89PNG\r\n\x1a\n",
                goal="g",
                step_title="t",
                step_description="d",
                image_width=100,
                image_height=100,
            )


def test_filter_free_vision_models_excludes_paid_text_only():
    catalog = [
        {
            "id": "paid/text",
            "pricing": {"prompt": "0.000001", "completion": "0"},
            "architecture": {"input_modalities": ["text", "image"]},
        },
        {
            "id": "free/text-only",
            "pricing": {"prompt": "0", "completion": "0"},
            "architecture": {"input_modalities": ["text"]},
        },
        {
            "id": "qwen/qwen3.8-27b:free",
            "pricing": {"prompt": "0", "completion": "0"},
            "architecture": {"input_modalities": ["text", "image"]},
        },
        {
            "id": "openrouter/free",
            "pricing": {"prompt": "0", "completion": "0"},
            "architecture": {"input_modalities": ["text", "image"]},
        },
    ]
    ids = filter_free_vision_models(catalog)
    assert "qwen/qwen3.8-27b:free" in ids
    assert "openrouter/free" in ids
    assert "paid/text" not in ids
    assert "free/text-only" not in ids


def test_openrouter_free_sorted_last():
    ordered = order_free_vision_model_ids(
        ["openrouter/free", "google/gemma-4-31b-it:free", "qwen/qwen3.8-27b:free"]
    )
    assert ordered[-1] == "openrouter/free"


@pytest.mark.asyncio
async def test_explicit_fallback_list_used():
    candidates = await resolve_vlm_model_candidates(
        primary_model="primary",
        explicit_fallbacks="model-b,model-c",
    )
    assert candidates == ["primary", "model-b", "model-c"]


@pytest.mark.asyncio
async def test_no_infinite_retry_loop():
    model = OpenRouterVisionLanguageModel(
        api_key="test-key",
        model="model-a",
        candidate_models=["model-a"],
    )
    call_mock = AsyncMock(
        return_value=type(
            "R",
            (),
            {
                "model": "model-a",
                "elements": [],
                "http_status": 500,
                "error_reason": "server",
                "success": False,
            },
        )()
    )
    with patch("app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm", new=call_mock):
        await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    assert call_mock.await_count <= 2


@pytest.mark.asyncio
async def test_logs_never_contain_api_key(caplog):
    caplog.set_level(logging.INFO, logger="app.ai.vision.providers.openrouter_resilient")
    model = OpenRouterVisionLanguageModel(
        api_key="super-secret-key-12345",
        model="model-a",
        candidate_models=["model-a"],
    )

    async def fake_call(**kwargs):
        return type(
            "R",
            (),
            {
                "model": "model-a",
                "elements": [],
                "http_status": 429,
                "error_reason": "rate",
                "success": False,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        await model.analyze_screen(
            b"\x89PNG\r\n\x1a\n",
            goal="g",
            step_title="t",
            step_description="d",
            image_width=100,
            image_height=100,
        )
    blob = caplog.text + "\n".join(model.attempt_log.format_lines())
    assert "super-secret-key" not in blob


@pytest.mark.asyncio
async def test_harness_reports_attempt_trace(tmp_path, monkeypatch):
    from pathlib import Path as P
    from PIL import Image

    backend = P(__file__).resolve().parents[1]
    examples = backend / "examples"
    import sys

    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    if str(examples) not in sys.path:
        sys.path.insert(0, str(examples))
    from live_vlm_harness import run_live_vlm_harness

    from app.ai.vision.providers.openrouter import OpenRouterVisionLanguageModel

    monkeypatch.setenv("SWIFY_VLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    from app.config import get_settings

    get_settings.cache_clear()

    png = tmp_path / "s.png"
    Image.new("RGB", (640, 480), (255, 255, 255)).save(png)

    vlm = OpenRouterVisionLanguageModel(
        api_key="k",
        model="model-a",
        candidate_models=["model-a", "model-b"],
    )

    async def fake_call(**kwargs):
        if kwargs["model"] == "model-a":
            return type(
                "R",
                (),
                {
                    "model": "model-a",
                    "elements": [],
                    "http_status": 429,
                    "error_reason": "rate",
                    "success": False,
                },
            )()
        return type(
            "R",
            (),
            {
                "model": "model-b",
                "elements": [
                    DetectedUIElement(
                        role=UIRole.SEARCH_BOX,
                        description="x",
                        text="Search",
                        bounds=ElementBounds(x=80, y=80, width=120, height=28),
                        confidence=0.9,
                    )
                ],
                "http_status": None,
                "error_reason": "",
                "success": True,
            },
        )()

    with patch(
        "app.ai.vision.providers.openrouter_resilient.call_openrouter_vlm",
        new=AsyncMock(side_effect=fake_call),
    ):
        result = await run_live_vlm_harness(
            image=png,
            goal="Teach me how to search Google",
            vlm=vlm,
        )
    assert any("429" in line for line in result.vlm_trace)
    assert result.vlm_success_model == "model-b"
    # Direct analyze_screen + VlmScreenUnderstanding.analyze_frame => two VLM passes.
    assert len(result.vlm_trace) >= 4
