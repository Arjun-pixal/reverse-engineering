from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import ConflictError
from app.models.analysis_job import AnalysisJob
from app.models.analysis_result import AnalysisResult
from app.models.apk_artifact import ApkArtifact
from app.models.project import Project
from app.services.diagnostics_analyzer import analyze_deep_diagnostics
from app.services.static_analyzer import (
    build_archive_inventory,
    build_performance_findings,
    build_security_findings,
    classify_permissions,
    detect_available_tools,
    detect_dependencies_and_apis,
    detect_frameworks,
    parse_manifest_components,
)
from app.services.storage import StorageAdapter

logger = logging.getLogger(__name__)

# Process-local cancellation registry for Docker-free threaded jobs
_cancelled_jobs: set[str] = set()
_cancel_lock = threading.Lock()


def request_job_cancellation(job_id: str) -> None:
    with _cancel_lock:
        _cancelled_jobs.add(job_id)


def _is_cancelled(job_id: str) -> bool:
    with _cancel_lock:
        return job_id in _cancelled_jobs


def _clear_cancelled(job_id: str) -> None:
    with _cancel_lock:
        _cancelled_jobs.discard(job_id)


def create_analysis_job(db: Session, project: Project, artifact: ApkArtifact) -> AnalysisJob:
    """Create a queued job while preventing duplicate active jobs for the same artifact."""
    existing_stmt = (
        select(AnalysisJob)
        .where(
            AnalysisJob.project_id == project.id,
            AnalysisJob.artifact_id == artifact.id,
            AnalysisJob.status.in_(["queued", "running"]),
        )
        .limit(1)
    )
    if db.execute(existing_stmt).scalar_one_or_none() is not None:
        raise ConflictError("An analysis job is already queued or running for this APK artifact.")

    job = AnalysisJob(
        project_id=project.id,
        artifact_id=artifact.id,
        status="queued",
        current_stage="queued",
        progress_percent=0,
        stage_results={},
    )
    db.add(job)
    project.status = "analyzing"
    db.commit()
    db.refresh(job)
    return job


def execute_analysis_pipeline(
    session_factory: sessionmaker[Session],
    storage: StorageAdapter,
    job_id: str,
) -> None:
    """Run all static analysis stages sequentially, persisting partial results after each stage."""
    db = session_factory()
    try:
        job = db.get(AnalysisJob, job_id)
        if job is None:
            return
        project = db.get(Project, job.project_id)
        artifact = db.get(ApkArtifact, job.artifact_id)
        if project is None or artifact is None:
            job.status = "failed"
            job.error_message = "Associated project or APK artifact no longer exists."
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return

        apk_path = storage.get_local_path(artifact.storage_key)
        meta = artifact.metadata_record

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        job.progress_percent = 5
        job.current_stage = "initializing"
        db.commit()

        stage_results: dict[str, Any] = {}
        tools_used = detect_available_tools()
        limitations: list[str] = []

        if not tools_used["jadx"]:
            limitations.append(
                "JADX CLI is not installed in this environment; Java/Kotlin decompiled source is unavailable (read-only archive/hex view provided)."
            )
        if not tools_used["apktool"]:
            limitations.append(
                "APKTool CLI is not installed in this environment; decoded XML resource layouts are unavailable."
            )
        if not tools_used["androguard"]:
            limitations.append(
                "Androguard is not installed; built-in pure-Python ZIP/AXML/DEX inspectors were used."
            )

        resources_summary: dict[str, Any] = {}
        source_index: list[dict[str, Any]] = []
        frameworks: list[dict[str, Any]] = []
        components: dict[str, Any] = {
            "activities": [],
            "services": [],
            "receivers": [],
            "providers": [],
            "application_flags": {},
            "verified": False,
        }
        permission_analysis: list[dict[str, Any]] = []
        dependencies: list[dict[str, Any]] = []
        api_references: list[dict[str, Any]] = []
        secret_hits: list[dict[str, Any]] = []
        security_findings: list[dict[str, Any]] = []
        performance_findings: list[dict[str, Any]] = []

        def check_cancel() -> bool:
            db.refresh(job)
            if job.status == "cancelled" or _is_cancelled(job_id):
                job.status = "cancelled"
                job.current_stage = "cancelled"
                job.completed_at = datetime.now(timezone.utc)
                project.status = "uploaded"
                db.commit()
                return True
            return False

        def update_stage(stage: str, pct: int, summary: dict[str, Any]) -> None:
            stage_results[stage] = summary
            job.current_stage = stage
            job.progress_percent = pct
            job.stage_results = dict(stage_results)
            db.commit()

        # Stage 1: Archive Inventory
        if check_cancel():
            return
        try:
            resources_summary, source_index = build_archive_inventory(apk_path)
            update_stage(
                "archive_inventory",
                20,
                {"status": "completed", "entries": resources_summary.get("total_entries", 0)},
            )
        except Exception as exc:
            limitations.append(f"Archive inventory stage failed: {exc}")
            update_stage("archive_inventory", 20, {"status": "failed", "error": str(exc)})

        # Stage 2: Framework Detection
        if check_cancel():
            return
        try:
            frameworks = detect_frameworks(apk_path)
            update_stage(
                "framework_detection",
                40,
                {"status": "completed", "detected": len(frameworks)},
            )
        except Exception as exc:
            limitations.append(f"Framework detection stage failed: {exc}")
            update_stage("framework_detection", 40, {"status": "failed", "error": str(exc)})

        # Stage 3: Manifest Components & Architecture
        if check_cancel():
            return
        try:
            components = parse_manifest_components(apk_path)
            total_comps = sum(
                len(components.get(k, [])) for k in ("activities", "services", "receivers", "providers")
            )
            update_stage(
                "manifest_architecture",
                55,
                {"status": "completed", "components": total_comps},
            )
        except Exception as exc:
            limitations.append(f"Manifest component stage failed: {exc}")
            update_stage("manifest_architecture", 55, {"status": "failed", "error": str(exc)})

        # Stage 4: Permissions & Dependencies
        if check_cancel():
            return
        try:
            declared_perms = meta.declared_permissions if meta else []
            permission_analysis = classify_permissions(declared_perms)
            dependencies, api_references, secret_hits = detect_dependencies_and_apis(apk_path)
            update_stage(
                "permission_dependency_scan",
                75,
                {
                    "status": "completed",
                    "permissions": len(permission_analysis),
                    "dependencies": len(dependencies),
                    "api_references": len(api_references),
                },
            )
        except Exception as exc:
            limitations.append(f"Dependency/API scan stage failed: {exc}")
            update_stage("permission_dependency_scan", 75, {"status": "failed", "error": str(exc)})

        # Stage 5: Security & Static Performance Observations
        if check_cancel():
            return
        try:
            signing_info = meta.signing_info if meta else {}
            dex_count = meta.dex_count if meta else 0
            native_abis = meta.native_abis if meta else []
            security_findings = build_security_findings(
                components=components,
                api_refs=api_references,
                permissions=permission_analysis,
                secret_hits=secret_hits,
                signing_info=signing_info,
            )
            performance_findings = build_performance_findings(
                file_size_bytes=artifact.file_size_bytes,
                dex_count=dex_count,
                resources_summary=resources_summary,
                native_abis=native_abis,
            )
            deep_diagnostics = analyze_deep_diagnostics(
                apk_path=apk_path,
                file_size_bytes=artifact.file_size_bytes,
                dex_count=dex_count,
                native_abis=native_abis,
                components=components,
                dependencies=dependencies,
                api_references=api_references,
                resources_summary=resources_summary,
                security_findings=security_findings,
            )
            resources_summary = {**resources_summary, "diagnostics": deep_diagnostics}
            update_stage(
                "security_performance_scan",
                92,
                {
                    "status": "completed",
                    "security_findings": len(security_findings),
                    "performance_findings": len(performance_findings),
                    "fix_plan_items": len(deep_diagnostics.get("fix_plan", [])),
                },
            )
        except Exception as exc:
            limitations.append(f"Security/performance stage failed: {exc}")
            update_stage("security_performance_scan", 92, {"status": "failed", "error": str(exc)})

        if any(f.get("name") == "Flutter" for f in frameworks):
            limitations.append(
                "Flutter AOT builds compile Dart into native snapshots (libapp.so) and cannot be converted back to complete original Dart source code."
            )

        # Persist final AnalysisResult
        result = AnalysisResult(
            project_id=project.id,
            artifact_id=artifact.id,
            job_id=job.id,
            frameworks=frameworks,
            components=components,
            dependencies=dependencies,
            api_references=api_references,
            resources_summary=resources_summary,
            permission_analysis=permission_analysis,
            security_findings=security_findings,
            performance_findings=performance_findings,
            source_index=source_index,
            tools_used=tools_used,
            limitations=limitations,
        )
        db.add(result)

        job.status = "completed"
        job.current_stage = "completed"
        job.progress_percent = 100
        job.completed_at = datetime.now(timezone.utc)
        project.status = "completed"
        project.updated_at = datetime.now(timezone.utc)
        db.commit()

        logger.info(
            "Analysis pipeline completed",
            extra={
                "event": "analysis_completed",
                "project_id": project.id,
                "artifact_id": artifact.id,
            },
        )
    except Exception as exc:
        logger.exception("Analysis pipeline failed unexpectedly", exc_info=exc)
        try:
            job = db.get(AnalysisJob, job_id)
            if job is not None:
                job.status = "failed"
                job.error_message = str(exc)
                job.completed_at = datetime.now(timezone.utc)
                project = db.get(Project, job.project_id)
                if project is not None:
                    project.status = "failed"
                db.commit()
        except Exception:
            db.rollback()
    finally:
        _clear_cancelled(job_id)
        db.close()


def launch_background_analysis(
    session_factory: sessionmaker[Session],
    storage: StorageAdapter,
    job_id: str,
) -> threading.Thread:
    """Launch sequential analysis in a background daemon thread (works without Docker/Redis)."""
    thread = threading.Thread(
        target=execute_analysis_pipeline,
        args=(session_factory, storage, job_id),
        name=f"analysis-{job_id[:8]}",
        daemon=True,
    )
    thread.start()
    return thread


def format_sse_event(event_name: str, data_json: str) -> str:
    return f"event: {event_name}\ndata: {data_json}\n\n"


def sleep_briefly(seconds: float = 0.5) -> None:
    time.sleep(seconds)
