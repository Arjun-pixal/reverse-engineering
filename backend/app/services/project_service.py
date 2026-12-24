from __future__ import annotations

import logging
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, PayloadTooLargeError
from app.models.apk_artifact import ApkArtifact
from app.models.apk_metadata import ApkMetadata
from app.models.project import Project
from app.schemas.apk import ApkArtifactResponse, ApkMetadataResponse
from app.services.apk_validator import validate_apk_file
from app.services.metadata_extractor import extract_apk_metadata
from app.services.storage import StorageAdapter

logger = logging.getLogger(__name__)


def get_owned_project(db: Session, project_id: str, owner_id: str) -> Project:
    stmt = select(Project).where(Project.id == project_id, Project.owner_id == owner_id)
    project = db.execute(stmt).scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def serialize_metadata(record: ApkMetadata | None, project_id: str) -> ApkMetadataResponse | None:
    if record is None:
        return None
    has_icon = bool(record.icon_storage_key)
    icon_url = (
        f"/api/v1/projects/{project_id}/artifacts/{record.artifact_id}/icon"
        if has_icon
        else None
    )
    return ApkMetadataResponse(
        id=record.id,
        artifact_id=record.artifact_id,
        app_name=record.app_name,
        package_name=record.package_name,
        version_name=record.version_name,
        version_code=record.version_code,
        min_sdk=record.min_sdk,
        target_sdk=record.target_sdk,
        compile_sdk=record.compile_sdk,
        has_icon=has_icon,
        icon_url=icon_url,
        icon_content_type=record.icon_content_type,
        has_manifest=record.has_manifest,
        has_dex=record.has_dex,
        dex_count=record.dex_count,
        native_abis=record.native_abis or [],
        declared_permissions=record.declared_permissions or [],
        signing_info=record.signing_info or {},
        extraction_engine=record.extraction_engine,
        extraction_limitations=record.extraction_limitations or [],
        extracted_at=record.extracted_at,
    )


def serialize_artifact(artifact: ApkArtifact) -> ApkArtifactResponse:
    return ApkArtifactResponse(
        id=artifact.id,
        project_id=artifact.project_id,
        original_filename=artifact.original_filename,
        sha256=artifact.sha256,
        file_size_bytes=artifact.file_size_bytes,
        entry_count=artifact.entry_count,
        uncompressed_size_bytes=artifact.uncompressed_size_bytes,
        compression_ratio=artifact.compression_ratio,
        is_duplicate=artifact.is_duplicate,
        duplicate_of_artifact_id=artifact.duplicate_of_artifact_id,
        uploaded_at=artifact.uploaded_at,
        metadata=serialize_metadata(artifact.metadata_record, artifact.project_id),
    )


async def process_apk_upload(
    db: Session,
    storage: StorageAdapter,
    settings: Settings,
    project: Project,
    upload_file: UploadFile,
) -> ApkArtifact:
    """Stream upload to a temp file, validate safely, detect duplicates, store, and extract metadata."""
    temp_path: Path | None = None
    stored_apk_key: str | None = None
    stored_icon_key: str | None = None

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".apk") as tmp:
            temp_path = Path(tmp.name)
            total_written = 0
            while chunk := await upload_file.read(1024 * 1024):
                total_written += len(chunk)
                if total_written > settings.max_upload_size_bytes:
                    raise PayloadTooLargeError(
                        f"APK file exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
                    )
                tmp.write(chunk)

        validated = validate_apk_file(temp_path, upload_file.filename, settings)

        # Check duplicate within the same user's scope only (never leak cross-user presence)
        existing_stmt = (
            select(ApkArtifact)
            .where(ApkArtifact.owner_id == project.owner_id, ApkArtifact.sha256 == validated.sha256)
            .order_by(ApkArtifact.uploaded_at.asc())
            .limit(1)
        )
        existing = db.execute(existing_stmt).scalar_one_or_none()
        is_duplicate = existing is not None
        duplicate_of_id = existing.id if existing is not None else None

        artifact_id = str(uuid.uuid4())
        apk_key = f"users/{project.owner_id}/projects/{project.id}/{artifact_id}.apk"
        stored_apk_key = storage.save_file(apk_key, temp_path)

        extracted = extract_apk_metadata(temp_path)

        icon_content_type = None
        if extracted.icon_bytes:
            ext = "webp" if extracted.icon_content_type == "image/webp" else "png"
            icon_key = f"users/{project.owner_id}/projects/{project.id}/{artifact_id}_icon.{ext}"
            stored_icon_key = storage.save_bytes(icon_key, extracted.icon_bytes)
            icon_content_type = extracted.icon_content_type

        artifact = ApkArtifact(
            id=artifact_id,
            project_id=project.id,
            owner_id=project.owner_id,
            original_filename=validated.sanitized_filename,
            storage_key=stored_apk_key,
            sha256=validated.sha256,
            file_size_bytes=validated.file_size_bytes,
            entry_count=validated.entry_count,
            uncompressed_size_bytes=validated.uncompressed_size_bytes,
            compression_ratio=validated.compression_ratio,
            is_duplicate=is_duplicate,
            duplicate_of_artifact_id=duplicate_of_id,
        )
        metadata_record = ApkMetadata(
            artifact_id=artifact_id,
            app_name=extracted.app_name,
            package_name=extracted.package_name,
            version_name=extracted.version_name,
            version_code=extracted.version_code,
            min_sdk=extracted.min_sdk,
            target_sdk=extracted.target_sdk,
            compile_sdk=extracted.compile_sdk,
            icon_storage_key=stored_icon_key,
            icon_content_type=icon_content_type,
            has_manifest=extracted.has_manifest,
            has_dex=extracted.has_dex,
            dex_count=extracted.dex_count,
            native_abis=extracted.native_abis,
            declared_permissions=extracted.declared_permissions,
            signing_info=extracted.signing_info,
            extraction_engine=extracted.extraction_engine,
            extraction_limitations=extracted.extraction_limitations,
        )

        db.add(artifact)
        db.add(metadata_record)
        project.status = "uploaded"
        project.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(artifact)
        db.refresh(metadata_record)

        logger.info(
            "APK uploaded and metadata extracted",
            extra={
                "event": "apk_uploaded",
                "user_id": project.owner_id,
                "project_id": project.id,
                "artifact_id": artifact.id,
            },
        )
        return artifact
    except Exception:
        db.rollback()
        if stored_apk_key:
            storage.delete(stored_apk_key)
        if stored_icon_key:
            storage.delete(stored_icon_key)
        raise
    finally:
        await upload_file.close()
        if temp_path and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                logger.warning("Failed to remove temporary upload file: %s", temp_path)


def delete_project_with_files(db: Session, storage: StorageAdapter, project: Project) -> None:
    keys_to_delete: list[str] = []
    for artifact in project.artifacts:
        if artifact.storage_key:
            keys_to_delete.append(artifact.storage_key)
        if artifact.metadata_record and artifact.metadata_record.icon_storage_key:
            keys_to_delete.append(artifact.metadata_record.icon_storage_key)

    db.delete(project)
    db.commit()

    for key in keys_to_delete:
        storage.delete(key)
