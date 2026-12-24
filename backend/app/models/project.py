from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)
    external_ai_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    owner = relationship("User", back_populates="projects")
    artifacts = relationship(
        "ApkArtifact",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="desc(ApkArtifact.uploaded_at)",
    )
    analysis_jobs = relationship(
        "AnalysisJob",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="desc(AnalysisJob.created_at)",
    )
    analysis_results = relationship(
        "AnalysisResult",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="desc(AnalysisResult.created_at)",
    )
