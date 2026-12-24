from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    artifact_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("apk_artifacts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("analysis_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    frameworks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    components: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    dependencies: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    api_references: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    resources_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    permission_analysis: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    security_findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    performance_findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    source_index: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    tools_used: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    project = relationship("Project", back_populates="analysis_results")
