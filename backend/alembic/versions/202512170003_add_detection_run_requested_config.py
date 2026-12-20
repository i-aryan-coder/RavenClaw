"""Add detection run requested config.

Revision ID: 202512170003
Revises: 202512170002
Create Date: 2025-12-17 00:03:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "202512170003"
down_revision: str | None = "202512170002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "detection_runs",
        sa.Column("requested_confidence_threshold", sa.Float(), nullable=True),
    )
    op.add_column(
        "detection_runs",
        sa.Column("requested_frame_limit", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("detection_runs", "requested_frame_limit")
    op.drop_column("detection_runs", "requested_confidence_threshold")
