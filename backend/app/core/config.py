from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "Reverse AI Studio"
    APP_VERSION: str = "0.2.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./reverse_ai_studio.db"

    SECRET_KEY: str = "dev-only-insecure-secret-change-before-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]

    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_PATH: str = "./storage"
    MINIO_ENDPOINT: str = ""
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""
    MINIO_BUCKET: str = "reverse-ai-studio"
    MINIO_SECURE: bool = False

    # Archive & upload safety limits
    MAX_UPLOAD_SIZE_MB: int = 250
    MAX_ARCHIVE_ENTRIES: int = 25_000
    MAX_UNCOMPRESSED_SIZE_MB: int = 1024
    MAX_COMPRESSION_RATIO: float = 50.0
    MAX_SINGLE_ENTRY_UNCOMPRESSED_MB: int = 250

    # Celery / Redis (Phase 3+)
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # AI providers (Phase 5+)
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | List[str]) -> List[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return json.loads(stripped)
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def max_uncompressed_size_bytes(self) -> int:
        return self.MAX_UNCOMPRESSED_SIZE_MB * 1024 * 1024

    @property
    def max_single_entry_uncompressed_bytes(self) -> int:
        return self.MAX_SINGLE_ENTRY_UNCOMPRESSED_MB * 1024 * 1024

    @property
    def local_storage_dir(self) -> Path:
        return Path(self.LOCAL_STORAGE_PATH).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
