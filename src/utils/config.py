"""Application configuration loaded from environment / .env file."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Strongly-typed settings.

    Required values must be set in `.env` or the process environment.
    """

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- secrets (no defaults, must be present) ---
    telegram_bot_token: str = Field(..., alias="TELEGRAM_BOT_TOKEN")
    anthropic_api_key: str = Field(..., alias="ANTHROPIC_API_KEY")

    # --- models ---
    sonnet_model: str = Field("claude-sonnet-4-6", alias="SONNET_MODEL")
    haiku_model: str = Field("claude-haiku-4-5-20251001", alias="HAIKU_MODEL")

    # --- storage ---
    database_url: str = Field(
        "sqlite+aiosqlite:///./study_assistant.db",
        alias="DATABASE_URL",
    )

    # --- logging ---
    log_level: str = Field("INFO", alias="LOG_LEVEL")

    # --- behaviour ---
    default_language: str = Field("ru", alias="DEFAULT_LANGUAGE")
    max_context_messages: int = Field(20, alias="MAX_CONTEXT_MESSAGES")
    sonnet_max_tokens: int = Field(4096, alias="SONNET_MAX_TOKENS")
    haiku_max_tokens: int = Field(512, alias="HAIKU_MAX_TOKENS")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor — read .env exactly once."""
    return Settings()  # type: ignore[call-arg]
