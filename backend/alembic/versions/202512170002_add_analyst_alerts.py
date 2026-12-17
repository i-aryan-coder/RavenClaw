"""Add analyst alerts.

Revision ID: 202512170002
Revises: 202512170001
Create Date: 2025-12-17 00:02:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "202512170002"
down_revision: str | None = "202512170001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analyst_alerts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("alert_type", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("evidence_resource_type", sa.String(length=80), nullable=False),
        sa.Column("evidence_resource_id", sa.String(length=36), nullable=False),
        sa.Column("recommended_review_step", sa.Text(), nullable=False),
        sa.Column("safety_boundary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_by", sa.String(length=120), nullable=True),
        sa.Column("acknowledged_note", sa.Text(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_analyst_alerts_alert_type"), "analyst_alerts", ["alert_type"])
    op.create_index(
        op.f("ix_analyst_alerts_evidence_resource_id"),
        "analyst_alerts",
        ["evidence_resource_id"],
    )
    op.create_index(op.f("ix_analyst_alerts_severity"), "analyst_alerts", ["severity"])
    op.create_index(op.f("ix_analyst_alerts_source_id"), "analyst_alerts", ["source_id"])
    op.create_index(op.f("ix_analyst_alerts_status"), "analyst_alerts", ["status"])


def downgrade() -> None:
    op.drop_index(op.f("ix_analyst_alerts_status"), table_name="analyst_alerts")
    op.drop_index(op.f("ix_analyst_alerts_source_id"), table_name="analyst_alerts")
    op.drop_index(op.f("ix_analyst_alerts_severity"), table_name="analyst_alerts")
    op.drop_index(op.f("ix_analyst_alerts_evidence_resource_id"), table_name="analyst_alerts")
    op.drop_index(op.f("ix_analyst_alerts_alert_type"), table_name="analyst_alerts")
    op.drop_table("analyst_alerts")
