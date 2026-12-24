from __future__ import annotations

import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="analysis.run_pipeline", max_retries=2, default_retry_delay=15)
def run_analysis_pipeline(self, job_id: str, project_id: str, artifact_id: str) -> dict[str, str]:
    """Placeholder task for Phase 3 sequential static analysis pipeline (JADX, APKTool, framework detection)."""
    logger.info(
        "Phase 3 analysis pipeline stub invoked",
        extra={"event": "analysis_stub", "project_id": project_id, "artifact_id": artifact_id},
    )
    return {
        "job_id": job_id,
        "status": "not_implemented",
        "message": "Full background analysis stages (JADX, APKTool, framework detection) are scheduled for Phase 3.",
    }
