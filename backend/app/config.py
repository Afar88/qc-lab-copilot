from __future__ import annotations

import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "QC Lab Copilot"
    app_version: str = "1.0.0"

    # Database: Neon Postgres URL (postgresql://...) for pgvector; empty -> local SQLite + cosine vector fallback
    database_url: str = ""
    sqlite_path: str = os.path.join(os.path.dirname(os.path.dirname(__file__)), "qc_lab_copilot.db")

    # Gemini API
    gemini_api_key: str = ""
    gemini_primary_model: str = "gemini-flash-lite-latest"
    gemini_fallback_model: str = "gemini-3.1-flash-lite"
    gemini_embedding_model: str = "text-embedding-004"

    # Orchestrator resilience settings
    llm_timeout_seconds: float = 18.0
    llm_max_retries: int = 1
    reviewer_max_retries: int = 2

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def use_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://"))

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
