from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ApkMetadata(Base):
    __tablename__ = "apk_metadata"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    artifact_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("apk_artifacts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    app_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    package_name: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    version_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    version_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    min_sdk: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_sdk: Mapped[str | None] = mapped_column(String(32), nullable=True)
    compile_sdk: Mapped[str | None] = mapped_column(String(32), nullable=True)
    icon_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    icon_content_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    has_manifest: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_dex: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dex_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    native_abis: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    declared_permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    signing_info: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    extraction_engine: Mapped[str] = mapped_column(String(64), nullable=False)
    extraction_limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    artifact = relationship("ApkArtifact", back_populates="metadata_record")
