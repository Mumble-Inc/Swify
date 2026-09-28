"""Environment configuration.

No secret has a default. `SWIFY_OPENROUTER_API_KEY` is read from the environment or a
local `.env`, which is git-ignored; when it is absent the model-assisted paths report
themselves unavailable instead of failing at request time.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SWIFY_", env_file=".env", extra="ignore"
    )

    app_name: str = "Swify Backend"
    debug: bool = False

    #: Tauri serves the webview from these origins.
    cors_origins: str = (
        "http://localhost:1420,http://127.0.0.1:1420,"
        "tauri://localhost,https://tauri.localhost,http://tauri.localhost"
    )

    #: Model provider credentials. Never committed; absent by default.
    #: Accepts the provider's conventional variable name as well as the prefixed one.
    openrouter_api_key: str = Field(
        default="",
        validation_alias=AliasChoices(
            "SWIFY_OPENROUTER_API_KEY", "OPENROUTER_API_KEY"
        ),
    )
    #: Plans goals that are not browser navigation.
    text_model: str = "google/gemini-2.0-flash-001"
    #: Locates controls when Accessibility cannot describe the window.
    vlm_model: str = "google/gemini-2.0-flash-001"
    #: Comma-separated models tried in order after the primary one fails.
    model_fallbacks: str = ""
    model_timeout_seconds: float = 25.0

    #: In-process limits. They reset when the process restarts and are not shared
    #: across multiple servers. There are no user accounts to quota against.
    rate_session_per_minute: int = 60
    rate_lesson_per_minute: int = 30
    rate_read_per_minute: int = 180
    rate_ws_per_minute: int = 30
    lessons_per_ip_per_day: int = 200
    #: Reject larger HTTP bodies before they are parsed. Screenshot bytes are files,
    #: not JSON, so this covers goals and accessibility trees.
    max_http_body_bytes: int = 2_000_000
    #: Caps model output. The planner and vision fallback both expect a short JSON object.
    max_model_output_tokens: int = 1024
    #: When true, the client IP is the first X-Forwarded-For hop. Leave false
    #: unless a trusted proxy is actually in front of this process.
    trust_proxy: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
