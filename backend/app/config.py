"""Environment-based configuration."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SWIFY_", env_file=".env", extra="ignore")

    app_name: str = "Swify Backend"
    debug: bool = False
    database_url: str = "sqlite:///./swify.db"
    cors_origins: str = "http://localhost:1420,http://127.0.0.1:1420,tauri://localhost"
    vlm_provider: str = ""
    vlm_model: str = "qwen/qwen3.8-27b:free"
    vlm_free_fallbacks: str = ""
    tutor_provider: str = "heuristic"
    tutor_model: str = "openrouter/free"
    tutor_timeout_seconds: float = 45.0
    frames_dir: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
