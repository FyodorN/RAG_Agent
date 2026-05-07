"""
app/config.py
Centralized application settings.

Все конфигурации читаются из переменных окружения / .env через
pydantic-settings, чтобы:
  - не было разбросанных os.getenv() по коду;
  - тесты могли переопределять конфиг через dependency override;
  - была валидация типов и дефолты в одном месте.

Совместимо с уже существующим .env.example (OPENAI_API_KEY, OPENAI_MODEL,
TOP_K, SESSION_TTL_MINUTES, API_TIMEOUT_SECONDS, ...).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Все настройки приложения. Один экземпляр на процесс"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- App ---
    app_env: Literal["development", "staging", "production", "test"] = Field(
        default="production", validation_alias="APP_ENV"
    )
    app_host: str = Field(default="0.0.0.0", validation_alias="APP_HOST")
    app_port: int = Field(default=8000, validation_alias="APP_PORT")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", validation_alias="LOG_LEVEL"
    )

    # --- LLM ---
    llm_provider: Literal["openai", "fake"] = Field(
        default="openai", validation_alias="LLM_PROVIDER"
    )
    openai_api_key: str | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", validation_alias="OPENAI_MODEL")
    openai_base_url: str | None = Field(default=None, validation_alias="OPENAI_BASE_URL")
    llm_temperature: float = Field(default=0.0, validation_alias="LLM_TEMPERATURE")
    llm_timeout_seconds: float = Field(default=30.0, validation_alias="LLM_TIMEOUT_SECONDS")

    # --- Knowledge base / Retrieval ---
    knowledge_base_dir: Path = Field(
        default=Path("knowledge_base/raw"),
        validation_alias="KNOWLEDGE_BASE_DIR",
    )
    top_k: int = Field(default=5, validation_alias="TOP_K", ge=1, le=20)
    max_context_docs: int = Field(default=5, validation_alias="MAX_CONTEXT_DOCS", ge=1)

    # --- Sessions / Memory ---
    session_ttl_minutes: int = Field(
        default=60, validation_alias="SESSION_TTL_MINUTES", ge=1
    )
    max_history_messages: int = Field(
        default=10, validation_alias="MAX_HISTORY_MESSAGES", ge=1
    )

    # --- Security / Limits ---
    api_timeout_seconds: float = Field(default=30.0, validation_alias="API_TIMEOUT_SECONDS")
    max_message_length: int = Field(default=2000, validation_alias="MAX_MESSAGE_LENGTH", ge=1)


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """FastAPI-dependency и общая точка доступа к настройкам"""
    return AppSettings()