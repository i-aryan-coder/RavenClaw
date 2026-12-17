"""Initial production schema.

Revision ID: 202512170001
Revises:
Create Date: 2025-12-17 00:01:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "202512170001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "video_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("uri", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("frame_sample_rate", sa.Float(), nullable=False),
        sa.Column("frame_count", sa.Integer(), nullable=False),
        sa.Column("extracted_frame_count", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("fps", sa.Float(), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "historical_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("synthetic_location", sa.String(length=160), nullable=True),
        sa.Column("source_reference", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_historical_records_category"), "historical_records", ["category"])

    op.create_table(
        "detection_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("detector_name", sa.String(length=80), nullable=False),
        sa.Column("detector_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_frames", sa.Integer(), nullable=False),
        sa.Column("processed_frames", sa.Integer(), nullable=False),
        sa.Column("detection_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_detection_runs_source_id"), "detection_runs", ["source_id"])

    op.create_table(
        "video_frames",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("frame_index", sa.Integer(), nullable=False),
        sa.Column("timestamp_seconds", sa.Float(), nullable=False),
        sa.Column("storage_uri", sa.Text(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_video_frames_source_id"), "video_frames", ["source_id"])

    op.create_table(
        "visual_observations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("frame_id", sa.String(length=36), nullable=False),
        sa.Column("frame_index", sa.Integer(), nullable=False),
        sa.Column("timestamp_seconds", sa.Float(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("bbox_x", sa.Float(), nullable=False),
        sa.Column("bbox_y", sa.Float(), nullable=False),
        sa.Column("bbox_width", sa.Float(), nullable=False),
        sa.Column("bbox_height", sa.Float(), nullable=False),
        sa.Column("evidence_uri", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["frame_id"], ["video_frames.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["detection_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_visual_observations_frame_id"), "visual_observations", ["frame_id"])
    op.create_index(op.f("ix_visual_observations_run_id"), "visual_observations", ["run_id"])
    op.create_index(op.f("ix_visual_observations_source_id"), "visual_observations", ["source_id"])

    op.create_table(
        "tracked_objects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("first_observation_id", sa.String(length=36), nullable=True),
        sa.Column("latest_observation_id", sa.String(length=36), nullable=True),
        sa.Column("observation_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["first_observation_id"], ["visual_observations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["latest_observation_id"], ["visual_observations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_tracked_objects_first_observation_id"), "tracked_objects", ["first_observation_id"]
    )
    op.create_index(
        op.f("ix_tracked_objects_latest_observation_id"),
        "tracked_objects",
        ["latest_observation_id"],
    )
    op.create_index(op.f("ix_tracked_objects_source_id"), "tracked_objects", ["source_id"])

    op.create_table(
        "movement_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("tracked_object_id", sa.String(length=36), nullable=True),
        sa.Column("start_observation_id", sa.String(length=36), nullable=True),
        sa.Column("end_observation_id", sa.String(length=36), nullable=True),
        sa.Column("start_timestamp_seconds", sa.Float(), nullable=False),
        sa.Column("end_timestamp_seconds", sa.Float(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("pixel_distance", sa.Float(), nullable=False),
        sa.Column("confidence_delta", sa.Float(), nullable=False),
        sa.Column("quality_score", sa.Float(), nullable=False),
        sa.Column("quality_note", sa.Text(), nullable=False),
        sa.Column("bbox_delta_json", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("reviewed_by", sa.String(length=120), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["end_observation_id"], ["visual_observations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["start_observation_id"], ["visual_observations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["tracked_object_id"], ["tracked_objects.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_movement_events_end_observation_id"), "movement_events", ["end_observation_id"]
    )
    op.create_index(
        op.f("ix_movement_events_end_timestamp_seconds"),
        "movement_events",
        ["end_timestamp_seconds"],
    )
    op.create_index(op.f("ix_movement_events_source_id"), "movement_events", ["source_id"])
    op.create_index(
        op.f("ix_movement_events_start_observation_id"), "movement_events", ["start_observation_id"]
    )
    op.create_index(
        op.f("ix_movement_events_start_timestamp_seconds"),
        "movement_events",
        ["start_timestamp_seconds"],
    )
    op.create_index(
        op.f("ix_movement_events_tracked_object_id"), "movement_events", ["tracked_object_id"]
    )

    op.create_table(
        "analyst_annotations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("observation_id", sa.String(length=36), nullable=False),
        sa.Column("analyst_name", sa.String(length=120), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["observation_id"], ["visual_observations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_analyst_annotations_observation_id"), "analyst_annotations", ["observation_id"]
    )

    op.create_table(
        "intelligence_reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("observed_facts", sa.Text(), nullable=False),
        sa.Column("historical_context", sa.Text(), nullable=False),
        sa.Column("review_flags", sa.Text(), nullable=False),
        sa.Column("uncertainty_notes", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("generation_method", sa.String(length=80), nullable=False),
        sa.Column("observation_count", sa.Integer(), nullable=False),
        sa.Column("verified_observation_count", sa.Integer(), nullable=False),
        sa.Column("historical_record_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_intelligence_reports_source_id"), "intelligence_reports", ["source_id"]
    )

    op.create_table(
        "agent_analysis_drafts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("base_report_id", sa.String(length=36), nullable=True),
        sa.Column("prompt_version", sa.String(length=40), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("draft_summary", sa.Text(), nullable=False),
        sa.Column("draft_analysis", sa.Text(), nullable=False),
        sa.Column("observed_facts", sa.Text(), nullable=False),
        sa.Column("historical_context", sa.Text(), nullable=False),
        sa.Column("uncertainty_notes", sa.Text(), nullable=False),
        sa.Column("citations_json", sa.Text(), nullable=False),
        sa.Column("unsupported_claims_json", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("reviewed_by", sa.String(length=120), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["base_report_id"], ["intelligence_reports.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_agent_analysis_drafts_source_id"), "agent_analysis_drafts", ["source_id"]
    )

    op.create_table(
        "operator_assistant_interactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("request_category", sa.String(length=80), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("recommended_review_steps", sa.Text(), nullable=False),
        sa.Column("response_options", sa.Text(), nullable=False),
        sa.Column("uncertainty_notes", sa.Text(), nullable=False),
        sa.Column("refusal_reason", sa.Text(), nullable=True),
        sa.Column("citations_json", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_operator_assistant_interactions_source_id"),
        "operator_assistant_interactions",
        ["source_id"],
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("actor", sa.String(length=120), nullable=False),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=36), nullable=True),
        sa.Column("source_id", sa.String(length=36), nullable=True),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_events_action"), "audit_events", ["action"])
    op.create_index(op.f("ix_audit_events_resource_id"), "audit_events", ["resource_id"])
    op.create_index(op.f("ix_audit_events_resource_type"), "audit_events", ["resource_type"])
    op.create_index(op.f("ix_audit_events_source_id"), "audit_events", ["source_id"])

    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=True),
        sa.Column("resource_type", sa.String(length=80), nullable=True),
        sa.Column("resource_id", sa.String(length=36), nullable=True),
        sa.Column("progress_current", sa.Integer(), nullable=False),
        sa.Column("progress_total", sa.Integer(), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["source_id"], ["video_sources.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_processing_jobs_job_type"), "processing_jobs", ["job_type"])
    op.create_index(op.f("ix_processing_jobs_resource_id"), "processing_jobs", ["resource_id"])
    op.create_index(op.f("ix_processing_jobs_source_id"), "processing_jobs", ["source_id"])
    op.create_index(op.f("ix_processing_jobs_status"), "processing_jobs", ["status"])


def downgrade() -> None:
    op.drop_index(op.f("ix_processing_jobs_status"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_source_id"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_resource_id"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_job_type"), table_name="processing_jobs")
    op.drop_table("processing_jobs")
    op.drop_index(op.f("ix_audit_events_source_id"), table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_resource_type"), table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_resource_id"), table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_action"), table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index(
        op.f("ix_operator_assistant_interactions_source_id"),
        table_name="operator_assistant_interactions",
    )
    op.drop_table("operator_assistant_interactions")
    op.drop_index(op.f("ix_agent_analysis_drafts_source_id"), table_name="agent_analysis_drafts")
    op.drop_table("agent_analysis_drafts")
    op.drop_index(op.f("ix_intelligence_reports_source_id"), table_name="intelligence_reports")
    op.drop_table("intelligence_reports")
    op.drop_index(op.f("ix_analyst_annotations_observation_id"), table_name="analyst_annotations")
    op.drop_table("analyst_annotations")
    op.drop_index(op.f("ix_movement_events_tracked_object_id"), table_name="movement_events")
    op.drop_index(op.f("ix_movement_events_start_timestamp_seconds"), table_name="movement_events")
    op.drop_index(op.f("ix_movement_events_start_observation_id"), table_name="movement_events")
    op.drop_index(op.f("ix_movement_events_source_id"), table_name="movement_events")
    op.drop_index(op.f("ix_movement_events_end_timestamp_seconds"), table_name="movement_events")
    op.drop_index(op.f("ix_movement_events_end_observation_id"), table_name="movement_events")
    op.drop_table("movement_events")
    op.drop_index(op.f("ix_tracked_objects_source_id"), table_name="tracked_objects")
    op.drop_index(op.f("ix_tracked_objects_latest_observation_id"), table_name="tracked_objects")
    op.drop_index(op.f("ix_tracked_objects_first_observation_id"), table_name="tracked_objects")
    op.drop_table("tracked_objects")
    op.drop_index(op.f("ix_visual_observations_source_id"), table_name="visual_observations")
    op.drop_index(op.f("ix_visual_observations_run_id"), table_name="visual_observations")
    op.drop_index(op.f("ix_visual_observations_frame_id"), table_name="visual_observations")
    op.drop_table("visual_observations")
    op.drop_index(op.f("ix_video_frames_source_id"), table_name="video_frames")
    op.drop_table("video_frames")
    op.drop_index(op.f("ix_detection_runs_source_id"), table_name="detection_runs")
    op.drop_table("detection_runs")
    op.drop_index(op.f("ix_historical_records_category"), table_name="historical_records")
    op.drop_table("historical_records")
    op.drop_table("video_sources")
