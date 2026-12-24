"""Initial schema for Reverse AI Studio (Phase 1 & Phase 2).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-24
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="created"),
        sa.Column("external_ai_consent", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_projects_owner_id", "projects", ["owner_id"], unique=False)

    op.create_table(
        "apk_artifacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("entry_count", sa.Integer(), nullable=False),
        sa.Column("uncompressed_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("compression_ratio", sa.Float(), nullable=False),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("duplicate_of_artifact_id", sa.String(length=36), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["duplicate_of_artifact_id"], ["apk_artifacts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index("ix_apk_artifacts_owner_id", "apk_artifacts", ["owner_id"], unique=False)
    op.create_index("ix_apk_artifacts_project_id", "apk_artifacts", ["project_id"], unique=False)
    op.create_index("ix_apk_artifacts_sha256", "apk_artifacts", ["sha256"], unique=False)

    op.create_table(
        "apk_metadata",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("artifact_id", sa.String(length=36), nullable=False),
        sa.Column("app_name", sa.String(length=255), nullable=True),
        sa.Column("package_name", sa.String(length=255), nullable=True),
        sa.Column("version_name", sa.String(length=128), nullable=True),
        sa.Column("version_code", sa.String(length=64), nullable=True),
        sa.Column("min_sdk", sa.String(length=32), nullable=True),
        sa.Column("target_sdk", sa.String(length=32), nullable=True),
        sa.Column("compile_sdk", sa.String(length=32), nullable=True),
        sa.Column("icon_storage_key", sa.String(length=512), nullable=True),
        sa.Column("icon_content_type", sa.String(length=64), nullable=True),
        sa.Column("has_manifest", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("has_dex", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("dex_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("native_abis", sa.JSON(), nullable=False),
        sa.Column("declared_permissions", sa.JSON(), nullable=False),
        sa.Column("signing_info", sa.JSON(), nullable=False),
        sa.Column("extraction_engine", sa.String(length=64), nullable=False),
        sa.Column("extraction_limitations", sa.JSON(), nullable=False),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["artifact_id"], ["apk_artifacts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("artifact_id"),
    )
    op.create_index("ix_apk_metadata_package_name", "apk_metadata", ["package_name"], unique=False)

    op.create_table(
        "analysis_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("artifact_id", sa.String(length=36), nullable=False),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("current_stage", sa.String(length=64), nullable=True),
        sa.Column("progress_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("stage_results", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["artifact_id"], ["apk_artifacts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analysis_jobs_celery_task_id", "analysis_jobs", ["celery_task_id"], unique=False)
    op.create_index("ix_analysis_jobs_project_id", "analysis_jobs", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_analysis_jobs_project_id", table_name="analysis_jobs")
    op.drop_index("ix_analysis_jobs_celery_task_id", table_name="analysis_jobs")
    op.drop_table("analysis_jobs")

    op.drop_index("ix_apk_metadata_package_name", table_name="apk_metadata")
    op.drop_table("apk_metadata")

    op.drop_index("ix_apk_artifacts_sha256", table_name="apk_artifacts")
    op.drop_index("ix_apk_artifacts_project_id", table_name="apk_artifacts")
    op.drop_index("ix_apk_artifacts_owner_id", table_name="apk_artifacts")
    op.drop_table("apk_artifacts")

    op.drop_index("ix_projects_owner_id", table_name="projects")
    op.drop_table("projects")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
