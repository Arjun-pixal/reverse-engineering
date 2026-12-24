from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.apk import ApkArtifactResponse, ApkMetadataResponse


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class ProjectUpdateConsentRequest(BaseModel):
    external_ai_consent: bool


class AnalysisJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    artifact_id: str
    status: str
    current_stage: str | None = None
    progress_percent: int = 0
    stage_results: dict[str, Any] = {}
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ProjectSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None = None
    status: str
    external_ai_consent: bool
    artifact_count: int = 0
    latest_artifact: ApkArtifactResponse | None = None
    created_at: datetime
    updated_at: datetime


class ProjectDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None = None
    status: str
    external_ai_consent: bool
    created_at: datetime
    updated_at: datetime
    artifacts: list[ApkArtifactResponse] = []
    latest_metadata: ApkMetadataResponse | None = None
    analysis_jobs: list[AnalysisJobResponse] = []


class ProjectHistoryResponse(BaseModel):
    project_id: str
    artifacts: list[ApkArtifactResponse]
    analysis_jobs: list[AnalysisJobResponse]
