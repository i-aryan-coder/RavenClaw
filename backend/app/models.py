from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_uuid() -> str:
    return str(uuid4())


class VideoSource(Base):
    __tablename__ = "video_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="file")
    uri: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="registered")
    frame_sample_rate: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    frame_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extracted_frame_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    frames: Mapped[list["VideoFrame"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    detection_runs: Mapped[list["DetectionRun"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    observations: Mapped[list["VisualObservation"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    reports: Mapped[list["IntelligenceReport"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    agent_drafts: Mapped[list["AgentAnalysisDraft"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    operator_interactions: Mapped[list["OperatorAssistantInteraction"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    tracked_objects: Mapped[list["TrackedObject"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    movement_events: Mapped[list["MovementEvent"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    analyst_alerts: Mapped[list["AnalystAlert"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class VideoFrame(Base):
    __tablename__ = "video_frames"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    frame_index: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    storage_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    source: Mapped[VideoSource] = relationship(back_populates="frames")
    observations: Mapped[list["VisualObservation"]] = relationship(back_populates="frame")


class DetectionRun(Base):
    __tablename__ = "detection_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    detector_name: Mapped[str] = mapped_column(String(80), nullable=False, default="baseline_cv")
    detector_version: Mapped[str] = mapped_column(String(40), nullable=False, default="0.1.0")
    requested_confidence_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    requested_frame_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    total_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detection_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    source: Mapped[VideoSource] = relationship(back_populates="detection_runs")
    observations: Mapped[list["VisualObservation"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class VisualObservation(Base):
    __tablename__ = "visual_observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("detection_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    frame_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_frames.id", ondelete="CASCADE"), index=True, nullable=False
    )
    frame_index: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_width: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_height: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    run: Mapped[DetectionRun] = relationship(back_populates="observations")
    source: Mapped[VideoSource] = relationship(back_populates="observations")
    frame: Mapped[VideoFrame] = relationship(back_populates="observations")
    annotations: Mapped[list["AnalystAnnotation"]] = relationship(
        back_populates="observation", cascade="all, delete-orphan"
    )
    started_movement_events: Mapped[list["MovementEvent"]] = relationship(
        back_populates="start_observation",
        foreign_keys="MovementEvent.start_observation_id",
    )
    ended_movement_events: Mapped[list["MovementEvent"]] = relationship(
        back_populates="end_observation",
        foreign_keys="MovementEvent.end_observation_id",
    )


class TrackedObject(Base):
    __tablename__ = "tracked_objects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    first_observation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("visual_observations.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    latest_observation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("visual_observations.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    observation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    source: Mapped[VideoSource] = relationship(back_populates="tracked_objects")
    first_observation: Mapped[VisualObservation | None] = relationship(
        foreign_keys=[first_observation_id]
    )
    latest_observation: Mapped[VisualObservation | None] = relationship(
        foreign_keys=[latest_observation_id]
    )
    movement_events: Mapped[list["MovementEvent"]] = relationship(back_populates="tracked_object")


class MovementEvent(Base):
    __tablename__ = "movement_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tracked_object_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tracked_objects.id", ondelete="SET NULL"), index=True, nullable=True
    )
    start_observation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("visual_observations.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    end_observation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("visual_observations.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    start_timestamp_seconds: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    end_timestamp_seconds: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(
        String(80), nullable=False, default="movement_candidate"
    )
    pixel_distance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence_delta: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quality_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    bbox_delta_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[VideoSource] = relationship(back_populates="movement_events")
    tracked_object: Mapped[TrackedObject | None] = relationship(back_populates="movement_events")
    start_observation: Mapped[VisualObservation | None] = relationship(
        back_populates="started_movement_events",
        foreign_keys=[start_observation_id],
    )
    end_observation: Mapped[VisualObservation | None] = relationship(
        back_populates="ended_movement_events",
        foreign_keys=[end_observation_id],
    )


class AnalystAnnotation(Base):
    __tablename__ = "analyst_annotations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    observation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("visual_observations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    analyst_name: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    observation: Mapped[VisualObservation] = relationship(back_populates="annotations")


class HistoricalRecord(Base):
    __tablename__ = "historical_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    synthetic_location: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class IntelligenceReport(Base):
    __tablename__ = "intelligence_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    observed_facts: Mapped[str] = mapped_column(Text, nullable=False)
    historical_context: Mapped[str] = mapped_column(Text, nullable=False)
    review_flags: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty_notes: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)
    generation_method: Mapped[str] = mapped_column(
        String(80), nullable=False, default="deterministic_v1"
    )
    observation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verified_observation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    historical_record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    source: Mapped[VideoSource] = relationship(back_populates="reports")


class AgentAnalysisDraft(Base):
    __tablename__ = "agent_analysis_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    base_report_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("intelligence_reports.id", ondelete="SET NULL"), nullable=True
    )
    prompt_version: Mapped[str] = mapped_column(String(40), nullable=False, default="agent_v1")
    model_name: Mapped[str] = mapped_column(
        String(120), nullable=False, default="deterministic_mock"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    draft_summary: Mapped[str] = mapped_column(Text, nullable=False)
    draft_analysis: Mapped[str] = mapped_column(Text, nullable=False)
    observed_facts: Mapped[str] = mapped_column(Text, nullable=False)
    historical_context: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty_notes: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[str] = mapped_column(Text, nullable=False)
    unsupported_claims_json: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[VideoSource] = relationship(back_populates="agent_drafts")
    base_report: Mapped[IntelligenceReport | None] = relationship()


class OperatorAssistantInteraction(Base):
    __tablename__ = "operator_assistant_interactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="answered")
    request_category: Mapped[str] = mapped_column(String(80), nullable=False)
    model_name: Mapped[str] = mapped_column(
        String(120), nullable=False, default="deterministic_mock"
    )
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_review_steps: Mapped[str] = mapped_column(Text, nullable=False)
    response_options: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty_notes: Mapped[str] = mapped_column(Text, nullable=False)
    refusal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    citations_json: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    source: Mapped[VideoSource] = relationship(back_populates="operator_interactions")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor: Mapped[str] = mapped_column(String(120), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    source_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="SET NULL"), index=True, nullable=True
    )
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AnalystAlert(Base):
    __tablename__ = "analyst_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    alert_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="open")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    evidence_resource_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    recommended_review_step: Mapped[str] = mapped_column(Text, nullable=False)
    safety_boundary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    acknowledged_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    acknowledged_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[VideoSource] = relationship(back_populates="analyst_alerts")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="queued")
    source_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("video_sources.id", ondelete="SET NULL"), index=True, nullable=True
    )
    resource_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    progress_current: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

