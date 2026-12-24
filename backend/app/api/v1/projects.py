from __future__ import annotations

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.apk_artifact import ApkArtifact
from app.models.project import Project
from app.models.user import User
from app.schemas.apk import ApkArtifactResponse, ApkMetadataResponse
from app.schemas.project import (
    AnalysisJobResponse,
    ProjectCreateRequest,
    ProjectDetailResponse,
    ProjectHistoryResponse,
    ProjectSummaryResponse,
    ProjectUpdateConsentRequest,
)
from app.services.project_service import (
    delete_project_with_files,
    get_owned_project,
    process_apk_upload,
    serialize_artifact,
    serialize_metadata,
)
from app.services.storage import StorageAdapter, get_storage_adapter

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=list[ProjectSummaryResponse])
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProjectSummaryResponse]:
    stmt = (
        select(Project)
        .where(Project.owner_id == current_user.id)
        .options(selectinload(Project.artifacts).selectinload(ApkArtifact.metadata_record))
        .order_by(Project.updated_at.desc())
    )
    projects = db.execute(stmt).scalars().all()
    summaries: list[ProjectSummaryResponse] = []
    for project in projects:
        latest = serialize_artifact(project.artifacts[0]) if project.artifacts else None
        summaries.append(
            ProjectSummaryResponse(
                id=project.id,
                name=project.name,
                description=project.description,
                status=project.status,
                external_ai_consent=project.external_ai_consent,
                artifact_count=len(project.artifacts),
                latest_artifact=latest,
                created_at=project.created_at,
                updated_at=project.updated_at,
            )
        )
    return summaries


@router.post("", response_model=ProjectSummaryResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectSummaryResponse:
    project = Project(
        owner_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        status="created",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return ProjectSummaryResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        status=project.status,
        external_ai_consent=project.external_ai_consent,
        artifact_count=0,
        latest_artifact=None,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.get("/{project_id}", response_model=ProjectDetailResponse)
def get_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectDetailResponse:
    stmt = (
        select(Project)
        .where(Project.id == project_id, Project.owner_id == current_user.id)
        .options(
            selectinload(Project.artifacts).selectinload(ApkArtifact.metadata_record),
            selectinload(Project.analysis_jobs),
        )
    )
    project = db.execute(stmt).scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found.")

    artifacts = [serialize_artifact(a) for a in project.artifacts]
    latest_metadata = (
        serialize_metadata(project.artifacts[0].metadata_record, project.id)
        if project.artifacts
        else None
    )
    jobs = [AnalysisJobResponse.model_validate(j) for j in project.analysis_jobs]
    return ProjectDetailResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        status=project.status,
        external_ai_consent=project.external_ai_consent,
        created_at=project.created_at,
        updated_at=project.updated_at,
        artifacts=artifacts,
        latest_metadata=latest_metadata,
        analysis_jobs=jobs,
    )


@router.patch("/{project_id}/consent", response_model=ProjectSummaryResponse)
def update_ai_consent(
    project_id: str,
    payload: ProjectUpdateConsentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectSummaryResponse:
    project = get_owned_project(db, project_id, current_user.id)
    project.external_ai_consent = payload.external_ai_consent
    db.commit()
    db.refresh(project)
    return ProjectSummaryResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        status=project.status,
        external_ai_consent=project.external_ai_consent,
        artifact_count=len(project.artifacts),
        latest_artifact=serialize_artifact(project.artifacts[0]) if project.artifacts else None,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage_adapter),
) -> Response:
    stmt = (
        select(Project)
        .where(Project.id == project_id, Project.owner_id == current_user.id)
        .options(selectinload(Project.artifacts).selectinload(ApkArtifact.metadata_record))
    )
    project = db.execute(stmt).scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found.")
    delete_project_with_files(db, storage, project)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/upload", response_model=ApkArtifactResponse, status_code=status.HTTP_201_CREATED)
async def upload_apk(
    project_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage_adapter),
    settings: Settings = Depends(get_settings),
) -> ApkArtifactResponse:
    project = get_owned_project(db, project_id, current_user.id)
    artifact = await process_apk_upload(db, storage, settings, project, file)
    return serialize_artifact(artifact)


@router.get("/{project_id}/metadata", response_model=ApkMetadataResponse)
def get_latest_metadata(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApkMetadataResponse:
    get_owned_project(db, project_id, current_user.id)
    stmt = (
        select(ApkArtifact)
        .where(ApkArtifact.project_id == project_id, ApkArtifact.owner_id == current_user.id)
        .options(selectinload(ApkArtifact.metadata_record))
        .order_by(ApkArtifact.uploaded_at.desc())
        .limit(1)
    )
    artifact = db.execute(stmt).scalar_one_or_none()
    if artifact is None or artifact.metadata_record is None:
        raise NotFoundError("No APK metadata is available for this project yet.")
    meta = serialize_metadata(artifact.metadata_record, project_id)
    assert meta is not None
    return meta


@router.get("/{project_id}/history", response_model=ProjectHistoryResponse)
def get_project_history(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectHistoryResponse:
    stmt = (
        select(Project)
        .where(Project.id == project_id, Project.owner_id == current_user.id)
        .options(
            selectinload(Project.artifacts).selectinload(ApkArtifact.metadata_record),
            selectinload(Project.analysis_jobs),
        )
    )
    project = db.execute(stmt).scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found.")
    return ProjectHistoryResponse(
        project_id=project.id,
        artifacts=[serialize_artifact(a) for a in project.artifacts],
        analysis_jobs=[AnalysisJobResponse.model_validate(j) for j in project.analysis_jobs],
    )


@router.get("/{project_id}/artifacts/{artifact_id}/icon")
def get_artifact_icon(
    project_id: str,
    artifact_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage_adapter),
) -> FileResponse:
    stmt = (
        select(ApkArtifact)
        .where(
            ApkArtifact.id == artifact_id,
            ApkArtifact.project_id == project_id,
            ApkArtifact.owner_id == current_user.id,
        )
        .options(selectinload(ApkArtifact.metadata_record))
    )
    artifact = db.execute(stmt).scalar_one_or_none()
    if artifact is None or artifact.metadata_record is None or not artifact.metadata_record.icon_storage_key:
        raise NotFoundError("Extracted application icon not found.")
    icon_path = storage.get_local_path(artifact.metadata_record.icon_storage_key)
    return FileResponse(
        path=icon_path,
        media_type=artifact.metadata_record.icon_content_type or "image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )
