from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import SessionLocal, get_db
from app.models.analysis_job import AnalysisJob
from app.models.apk_artifact import ApkArtifact
from app.models.project import Project
from app.models.user import User
from app.schemas.project import AnalysisJobResponse
from app.services.analysis_runner import (
    create_analysis_job,
    format_sse_event,
    launch_background_analysis,
    request_job_cancellation,
    sleep_briefly,
)
from app.services.project_service import get_owned_project
from app.services.storage import StorageAdapter, get_storage_adapter

router = APIRouter(prefix="/jobs", tags=["Analysis Jobs"])


@router.post("/projects/{project_id}/analyze", response_model=AnalysisJobResponse, status_code=status.HTTP_202_ACCEPTED)
def start_project_analysis(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage_adapter),
) -> AnalysisJobResponse:
    project = get_owned_project(db, project_id, current_user.id)
    stmt = (
        select(ApkArtifact)
        .where(ApkArtifact.project_id == project.id, ApkArtifact.owner_id == current_user.id)
        .order_by(ApkArtifact.uploaded_at.desc())
        .limit(1)
    )
    artifact = db.execute(stmt).scalar_one_or_none()
    if artifact is None:
        raise NotFoundError("Upload an APK file before starting static analysis.")

    job = create_analysis_job(db, project, artifact)
    # Reuse the active DB bind so tests using an isolated SQLite DB work seamlessly
    session_factory = sessionmaker(
        bind=db.get_bind(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    launch_background_analysis(session_factory, storage, job.id)
    return AnalysisJobResponse.model_validate(job)


@router.get("/{job_id}", response_model=AnalysisJobResponse)
def get_job_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisJobResponse:
    stmt = (
        select(AnalysisJob)
        .join(Project, Project.id == AnalysisJob.project_id)
        .where(AnalysisJob.id == job_id, Project.owner_id == current_user.id)
    )
    job = db.execute(stmt).scalar_one_or_none()
    if job is None:
        raise NotFoundError("Analysis job not found.")
    return AnalysisJobResponse.model_validate(job)


@router.post("/{job_id}/cancel", response_model=AnalysisJobResponse)
def cancel_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisJobResponse:
    stmt = (
        select(AnalysisJob)
        .join(Project, Project.id == AnalysisJob.project_id)
        .where(AnalysisJob.id == job_id, Project.owner_id == current_user.id)
    )
    job = db.execute(stmt).scalar_one_or_none()
    if job is None:
        raise NotFoundError("Analysis job not found.")

    if job.status in ("queued", "running"):
        request_job_cancellation(job.id)
        job.status = "cancelled"
        job.current_stage = "cancelled"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(job)
    return AnalysisJobResponse.model_validate(job)


@router.get("/{job_id}/events")
def stream_job_events(
    job_id: str,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Server-Sent Events stream for live stage-based analysis progress."""
    if not token:
        raise UnauthorizedError("Missing authentication token query parameter.")
    try:
        payload = decode_access_token(token)
    except ValueError as exc:
        raise UnauthorizedError(str(exc)) from exc
    user_id = str(payload["sub"])

    # Verify ownership before opening stream
    stmt = (
        select(AnalysisJob)
        .join(Project, Project.id == AnalysisJob.project_id)
        .where(AnalysisJob.id == job_id, Project.owner_id == user_id)
    )
    if db.execute(stmt).scalar_one_or_none() is None:
        raise NotFoundError("Analysis job not found.")

    def event_generator() -> Iterator[str]:
        last_signature = ""
        for _ in range(180):  # ~90s max stream window
            with SessionLocal() as poll_db:
                job = poll_db.get(AnalysisJob, job_id)
                if job is None:
                    yield format_sse_event("error", json.dumps({"message": "Job removed"}))
                    return
                body = {
                    "id": job.id,
                    "status": job.status,
                    "current_stage": job.current_stage,
                    "progress_percent": job.progress_percent,
                    "stage_results": job.stage_results or {},
                    "error_message": job.error_message,
                }
                sig = json.dumps(body, sort_keys=True)
                if sig != last_signature:
                    yield format_sse_event("progress", sig)
                    last_signature = sig
                if job.status in ("completed", "failed", "cancelled"):
                    yield format_sse_event("done", sig)
                    return
            sleep_briefly(0.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
