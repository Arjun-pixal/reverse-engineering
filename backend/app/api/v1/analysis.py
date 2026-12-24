from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, NotFoundError
from app.db.session import get_db
from app.models.analysis_result import AnalysisResult
from app.models.apk_artifact import ApkArtifact
from app.models.user import User
from app.services.ai_service import answer_project_question, get_ai_provider_status
from app.services.project_service import get_owned_project
from app.services.report_service import build_json_report, build_pdf_report
from app.services.static_analyzer import read_safe_archive_entry
from app.services.storage import StorageAdapter, get_storage_adapter

router = APIRouter(prefix="/projects/{project_id}", tags=["Analysis & Reports"])


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    provider: str = Field(default="local_evidence")


def _get_latest_artifact_and_result(
    db: Session,
    project_id: str,
    owner_id: str,
) -> tuple[ApkArtifact | None, AnalysisResult | None]:
    art_stmt = (
        select(ApkArtifact)
        .where(ApkArtifact.project_id == project_id, ApkArtifact.owner_id == owner_id)
        .options(selectinload(ApkArtifact.metadata_record))
        .order_by(ApkArtifact.uploaded_at.desc())
        .limit(1)
    )
    artifact = db.execute(art_stmt).scalar_one_or_none()
    res_stmt = (
        select(AnalysisResult)
        .where(AnalysisResult.project_id == project_id)
        .order_by(AnalysisResult.created_at.desc())
        .limit(1)
    )
    result = db.execute(res_stmt).scalar_one_or_none()
    return artifact, result


@router.get("/analysis/latest")
def get_latest_analysis(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    get_owned_project(db, project_id, current_user.id)
    _artifact, result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    if result is None:
        raise NotFoundError("No completed analysis results exist for this project yet.")
    return {
        "id": result.id,
        "project_id": result.project_id,
        "artifact_id": result.artifact_id,
        "job_id": result.job_id,
        "frameworks": result.frameworks,
        "components": result.components,
        "dependencies": result.dependencies,
        "api_references": result.api_references,
        "resources_summary": result.resources_summary,
        "permission_analysis": result.permission_analysis,
        "security_findings": result.security_findings,
        "performance_findings": result.performance_findings,
        "diagnostics": (result.resources_summary or {}).get("diagnostics"),
        "tools_used": result.tools_used,
        "limitations": result.limitations,
        "created_at": result.created_at.isoformat(),
    }


@router.get("/diagnostics")
def get_project_diagnostics(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    get_owned_project(db, project_id, current_user.id)
    _artifact, result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    if result is None:
        raise NotFoundError("No completed analysis diagnostics exist yet.")
    diag = (result.resources_summary or {}).get("diagnostics")
    if not diag:
        raise NotFoundError("Run Full Static Analysis again to generate deep lag & unwanted API diagnostics.")
    return diag


@router.get("/reports/fix-plan")
def download_fix_plan_json(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    project = get_owned_project(db, project_id, current_user.id)
    _artifact, result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    if result is None:
        raise NotFoundError("No completed analysis results exist yet.")
    diag = (result.resources_summary or {}).get("diagnostics") or {}
    payload = {
        "report_type": "Reverse AI Studio — Lag, Unwanted API & Fix Plan Report",
        "project_name": project.name,
        "static_pressure_level": diag.get("static_pressure_level", "Unknown"),
        "disclaimer": diag.get("disclaimer", ""),
        "summary": diag.get("summary", {}),
        "lag_indicators": diag.get("lag_indicators", []),
        "network_audit": diag.get("network_audit", []),
        "fix_plan": diag.get("fix_plan", []),
    }
    filename = f"reverse-ai-studio-fix-plan-{project.id[:8]}.json"
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/files")
def list_archive_files(
    project_id: str,
    search: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    get_owned_project(db, project_id, current_user.id)
    _artifact, result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    if result is None:
        return {"files": [], "truncated": False, "tools_used": {}}
    term = search.strip().lower()
    files = result.source_index or []
    if term:
        files = [f for f in files if term in f.get("path", "").lower()]
    return {
        "files": files,
        "truncated": bool((result.resources_summary or {}).get("truncated_index", False)),
        "tools_used": result.tools_used or {},
    }


@router.get("/files/content")
def get_archive_file_content(
    project_id: str,
    path: str = Query(min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage_adapter),
) -> dict[str, Any]:
    get_owned_project(db, project_id, current_user.id)
    artifact, _result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    if artifact is None:
        raise NotFoundError("No APK artifact found for this project.")
    apk_path = storage.get_local_path(artifact.storage_key)
    try:
        return read_safe_archive_entry(apk_path, path)
    except ValueError as exc:
        raise AppError(str(exc), status_code=400, code="invalid_archive_path") from exc
    except FileNotFoundError as exc:
        raise NotFoundError(str(exc)) from exc


@router.get("/assistant/providers")
def list_ai_providers(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    project = get_owned_project(db, project_id, current_user.id)
    return {
        "external_ai_consent": project.external_ai_consent,
        "providers": get_ai_provider_status(settings),
    }


@router.post("/assistant/chat")
async def chat_with_assistant(
    project_id: str,
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    project = get_owned_project(db, project_id, current_user.id)
    artifact, result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    meta = artifact.metadata_record if artifact else None
    return await answer_project_question(
        settings=settings,
        project=project,
        meta=meta,
        result=result,
        provider=payload.provider,
        question=payload.question,
    )


@router.get("/reports/json")
def download_json_report(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    project = get_owned_project(db, project_id, current_user.id)
    artifact, result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    meta = artifact.metadata_record if artifact else None
    report = build_json_report(project, artifact, meta, result)
    filename = f"reverse-ai-studio-{project.id[:8]}.json"
    return Response(
        content=json.dumps(report, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/pdf")
def download_pdf_report(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    project = get_owned_project(db, project_id, current_user.id)
    artifact, result = _get_latest_artifact_and_result(db, project_id, current_user.id)
    meta = artifact.metadata_record if artifact else None
    report = build_json_report(project, artifact, meta, result)
    pdf_bytes = build_pdf_report(report)
    filename = f"reverse-ai-studio-{project.id[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
