"""Add analysis_results table for Phases 3-6.

Revision ID: 0002_analysis_results
Revises: 0001_initial_schema
Create Date: 2026-12-24
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_analysis_results"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "analysis_results",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("artifact_id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("frameworks", sa.JSON(), nullable=False),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("dependencies", sa.JSON(), nullable=False),
        sa.Column("api_references", sa.JSON(), nullable=False),
        sa.Column("resources_summary", sa.JSON(), nullable=False),
        sa.Column("permission_analysis", sa.JSON(), nullable=False),
        sa.Column("security_findings", sa.JSON(), nullable=False),
        sa.Column("performance_findings", sa.JSON(), nullable=False),
        sa.Column("source_index", sa.JSON(), nullable=False),
        sa.Column("tools_used", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["artifact_id"], ["apk_artifacts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["analysis_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analysis_results_artifact_id", "analysis_results", ["artifact_id"], unique=False)
    op.create_index("ix_analysis_results_project_id", "analysis_results", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_analysis_results_project_id", table_name="analysis_results")
    op.drop_index("ix_analysis_results_artifact_id", table_name="analysis_results")
    op.drop_table("analysis_results")
