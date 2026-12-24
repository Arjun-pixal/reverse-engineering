from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


class StorageAdapter(Protocol):
    def save_bytes(self, key: str, data: bytes) -> str:
        ...

    def save_file(self, key: str, source_path: Path) -> str:
        ...

    def read_bytes(self, key: str) -> bytes:
        ...

    def get_local_path(self, key: str) -> Path:
        ...

    def delete(self, key: str) -> None:
        ...


class LocalStorageAdapter:
    """Secure local filesystem storage using UUID keys and strict root containment."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, key: str) -> Path:
        if not key or "\x00" in key or key.startswith(("/", "\\")):
            raise AppError("Invalid storage key.", status_code=400, code="invalid_storage_key")
        candidate = (self.base_dir / key).resolve()
        try:
            candidate.relative_to(self.base_dir)
        except ValueError as exc:
            raise AppError(
                "Attempted path traversal outside storage root.",
                status_code=400,
                code="invalid_storage_key",
            ) from exc
        return candidate

    def save_bytes(self, key: str, data: bytes) -> str:
        dest = self._resolve_safe_path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return key

    def save_file(self, key: str, source_path: Path) -> str:
        dest = self._resolve_safe_path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with source_path.open("rb") as src, dest.open("wb") as dst:
            while chunk := src.read(1024 * 1024):
                dst.write(chunk)
        return key

    def read_bytes(self, key: str) -> bytes:
        target = self._resolve_safe_path(key)
        if not target.is_file():
            raise AppError("Stored file not found.", status_code=404, code="file_not_found")
        return target.read_bytes()

    def get_local_path(self, key: str) -> Path:
        target = self._resolve_safe_path(key)
        if not target.is_file():
            raise AppError("Stored file not found.", status_code=404, code="file_not_found")
        return target

    def delete(self, key: str) -> None:
        if not key:
            return
        try:
            target = self._resolve_safe_path(key)
            if target.is_file():
                target.unlink()
        except AppError:
            logger.warning("Refused to delete invalid storage key: %s", key)


class MinIOStorageAdapter:
    """Optional S3/MinIO storage adapter interface (configured via env vars)."""

    def __init__(self, settings: Settings) -> None:
        if not settings.MINIO_ENDPOINT or not settings.MINIO_ACCESS_KEY or not settings.MINIO_SECRET_KEY:
            raise AppError(
                "MinIO storage backend is selected, but MINIO_ENDPOINT/ACCESS_KEY/SECRET_KEY are missing.",
                status_code=500,
                code="storage_config_error",
            )
        raise AppError(
            "MinIO adapter requires the optional 'minio' Python package and configured MinIO server.",
            status_code=501,
            code="storage_backend_unavailable",
        )


def get_storage_adapter() -> StorageAdapter:
    settings = get_settings()
    if settings.STORAGE_BACKEND.lower() == "minio":
        return MinIOStorageAdapter(settings)  # type: ignore[return-value]
    return LocalStorageAdapter(settings.local_storage_dir)
