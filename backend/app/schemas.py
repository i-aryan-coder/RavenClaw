from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["file", "rtsp", "webrtc", "synthetic"]
SourceStatus = Literal["registered", "running", "stopped", "completed", "error"]
SourceHealthStatus = Literal["healthy", "stale", "offline", "error", "pending"]
SourceHealthDiagnosticState = Literal[
    "ready", "warming_up", "stale", "offline", "error", "missing_evidence"
]
DetectionRunStatus = Literal["queued", "running", "completed", "error"]
DetectorName = Literal["baseline_cv", "yolo"]
ObservationCategory = Literal["vehicle_like", "person_like", "unknown_object"]
VerificationStatus = Literal["unverified", "verified", "rejected", "needs_review"]
ProcessingJobStatus = Literal["queued", "running", "completed", "error"]
TrackingStatus = Literal["active", "archived"]
AlertSeverity = Literal["low", "medium", "high"]
AlertStatus = Literal["open", "acknowledged", "resolved"]


class AnalystAlertRead(BaseModel):
    id: str
    source_id: str
    alert_type: str
    severity: AlertSeverity
    status: AlertStatus
    title: str
    summary: str
    evidence_resource_type: str
    evidence_resource_id: str
    recommended_review_step: str
    safety_boundary: str
    created_at: datetime
    acknowledged_by: str | None
    acknowledged_note: str | None
    acknowledged_at: datetime | None
    resolved_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class AnalystAlertListResponse(BaseModel):
    items: list[AnalystAlertRead]


class MovementAlertCreate(BaseModel):
    severity: AlertSeverity = "medium"
    analyst_name: str = Field(default="system", min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class AnalystAlertUpdate(BaseModel):
    status: AlertStatus
    analyst_name: str = Field(min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class AnalystAlertActionResponse(BaseModel):
    alert: AnalystAlertRead
    message: str


class RtspRuntimeSourcePreview(BaseModel):
    index: int
    name: str
    uri_redacted: str
    valid: bool
    issues: list[str]


class RtspRuntimePreviewResponse(BaseModel):
    configured: bool
    source_count: int
    valid_count: int
    items: list[RtspRuntimeSourcePreview]
    issues: list[str]
    safety_boundary: str = (
        "RTSP runtime configuration is private environment data for evidence collection only; "
        "preview responses redact credentials and do not write sources to the database."
    )


class RtspRuntimeImportItem(BaseModel):
    source_id: str
    name: str
    action: Literal["created", "updated"]
    uri_redacted: str


class RtspRuntimeImportResponse(BaseModel):
    success: bool
    imported_count: int
    created_count: int
    updated_count: int
    items: list[RtspRuntimeImportItem]
    message: str
    safety_boundary: str = (
        "RTSP source import stores private environment configuration in the local database for "
        "evidence collection only; responses redact credentials and do not start streams."
    )


class ProcessingJobRead(BaseModel):
    id: str
    job_type: str
    status: ProcessingJobStatus
    source_id: str | None
    resource_type: str | None
    resource_id: str | None
    progress_current: int
    progress_total: int
    message: str | None
    error: str | None
    metadata: dict[str, str | int | float | bool | None]
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class ProcessingJobListResponse(BaseModel):
    items: list[ProcessingJobRead]


class RetentionCleanupRequest(BaseModel):
    source_ids: list[str] | None = None
    retention_hours: int | None = Field(default=None, gt=0, le=168)
    actor: str = Field(default="system-retention-cleanup", min_length=1, max_length=120)


class RetentionCleanupSourceResult(BaseModel):
    source_id: str
    source_name: str
    pruned_frame_count: int
    deleted_file_count: int
    missing_file_count: int


class RetentionCleanupResponse(BaseModel):
    retention_hours: int
    cutoff_at: datetime
    source_count: int
    total_pruned_frames: int
    total_deleted_files: int
    total_missing_files: int
    items: list[RetentionCleanupSourceResult]
    job: ProcessingJobRead
    safety_boundary: str


class VideoSourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    source_type: SourceType = "file"
    uri: str = Field(min_length=1)
    frame_sample_rate: float | None = Field(default=None, gt=0, le=30)


class SourceHealthDiagnostic(BaseModel):
    state: SourceHealthDiagnosticState
    summary: str
    detail: str
    operator_next_step: str
    action_required: bool


class VideoSourceRead(BaseModel):
    id: str
    name: str
    source_type: SourceType
    uri: str
    status: SourceStatus
    frame_sample_rate: float
    frame_count: int
    extracted_frame_count: int
    width: int | None
    height: int | None
    fps: float | None
    duration_seconds: float | None
    last_error: str | None
    health_status: SourceHealthStatus
    health_diagnostic: SourceHealthDiagnostic
    latest_frame_at: datetime | None
    seconds_since_latest_frame: float | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VideoFrameRead(BaseModel):
    id: str
    source_id: str
    frame_index: int
    timestamp_seconds: float
    storage_uri: str | None
    width: int
    height: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VideoSourceListResponse(BaseModel):
    items: list[VideoSourceRead]


class VideoFrameListResponse(BaseModel):
    items: list[VideoFrameRead]


class SourceActionResponse(BaseModel):
    source: VideoSourceRead
    message: str
    job: ProcessingJobRead | None = None


class MultiFeedActionRequest(BaseModel):
    source_ids: list[str] | None = Field(default=None, min_length=1, max_length=5)


class MultiFeedActionItem(BaseModel):
    source: VideoSourceRead
    message: str
    job: ProcessingJobRead | None = None


class MultiFeedActionResponse(BaseModel):
    success: bool
    action: Literal["start", "stop"]
    requested_count: int
    affected_count: int
    items: list[MultiFeedActionItem]
    safety_boundary: str = (
        "Multi-feed controls collect video evidence for human analyst review only; they do not "
        "direct drones, identify targets, recommend engagement, or provide operational action "
        "guidance."
    )


class MultiFeedHealthResponse(BaseModel):
    source_count: int
    running_count: int
    healthy_count: int
    stale_count: int
    pending_count: int
    error_count: int
    offline_count: int
    items: list[VideoSourceRead]
    safety_boundary: str = (
        "Feed health summarizes source connectivity and stored frame recency for evidence review; "
        "it is not an operational readiness or targeting recommendation."
    )


class DetectionRunCreate(BaseModel):
    detector_name: DetectorName = "baseline_cv"
    frame_limit: int | None = Field(default=None, ge=1, le=1000)
    confidence_threshold: float = Field(default=0.35, ge=0.0, le=1.0)


class DetectionRunRead(BaseModel):
    id: str
    source_id: str
    detector_name: str
    detector_version: str
    requested_confidence_threshold: float | None
    requested_frame_limit: int | None
    status: DetectionRunStatus
    total_frames: int
    processed_frames: int
    detection_count: int
    last_error: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VisualObservationRead(BaseModel):
    id: str
    run_id: str
    source_id: str
    frame_id: str
    frame_index: int
    timestamp_seconds: float
    category: ObservationCategory
    label: str
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    evidence_uri: str | None
    verification_status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ObservationVerificationUpdate(BaseModel):
    verification_status: VerificationStatus


class TrackedObjectRead(BaseModel):
    id: str
    source_id: str
    category: ObservationCategory
    label: str
    first_observation_id: str | None
    latest_observation_id: str | None
    observation_count: int
    status: TrackingStatus
    verification_status: VerificationStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TrackedObjectListResponse(BaseModel):
    items: list[TrackedObjectRead]


class MovementEventCreate(BaseModel):
    start_observation_id: str
    end_observation_id: str
    event_type: str = Field(default="movement_candidate", max_length=80)
    min_pixel_distance: float = Field(default=0.0, ge=0.0)
    summary: str | None = Field(default=None, max_length=2000)
    note: str | None = Field(default=None, max_length=2000)


class MovementEventRead(BaseModel):
    id: str
    source_id: str
    tracked_object_id: str | None
    start_observation_id: str | None
    end_observation_id: str | None
    start_timestamp_seconds: float
    end_timestamp_seconds: float
    category: ObservationCategory
    event_type: str
    pixel_distance: float
    confidence_delta: float
    quality_score: float
    quality_note: str
    bbox_delta: dict[str, float]
    summary: str
    verification_status: VerificationStatus
    reviewed_by: str | None
    review_note: str | None
    created_at: datetime
    reviewed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class MovementEventListResponse(BaseModel):
    items: list[MovementEventRead]
    safety_boundary: str = (
        "Movement candidates are temporal evidence for human analyst review only; "
        "this does not infer hostile intent or provide operational direction, autonomous action, "
        "or use-of-force guidance."
    )


class MovementCandidateGenerationRequest(BaseModel):
    lookback_minutes: float = Field(default=30.0, gt=0.0, le=24 * 60)
    max_candidates: int = Field(default=25, ge=1, le=100)
    max_pair_gap_seconds: float = Field(default=300.0, gt=0.0, le=24 * 60 * 60)
    min_pixel_distance: float = Field(default=12.0, ge=0.0)
    min_confidence: float = Field(default=0.35, ge=0.0, le=1.0)


class MovementCandidateGenerationResponse(BaseModel):
    created_count: int
    reused_count: int
    skipped_count: int
    items: list[MovementEventRead]
    safety_boundary: str = (
        "Generated movement candidates are unverified temporal evidence for human analyst review; "
        "they do not infer hostile intent, direct drones, recommend field response, or provide "
        "operational action guidance."
    )


class MovementEventReviewUpdate(BaseModel):
    verification_status: VerificationStatus
    analyst_name: str = Field(min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class MovementEventActionResponse(BaseModel):
    event: MovementEventRead
    message: str


class AnalystAnnotationCreate(BaseModel):
    analyst_name: str = Field(min_length=1, max_length=120)
    note: str = Field(min_length=1, max_length=2000)


class AnalystAnnotationRead(BaseModel):
    id: str
    observation_id: str
    analyst_name: str
    note: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AnalystAnnotationListResponse(BaseModel):
    items: list[AnalystAnnotationRead]


class HistoricalRecordCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    category: ObservationCategory
    synthetic_location: str | None = Field(default=None, max_length=160)
    source_reference: str | None = Field(default=None, max_length=1000)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    verification_status: VerificationStatus = "unverified"
    occurred_at: datetime | None = None


class HistoricalRecordRead(BaseModel):
    id: str
    title: str
    description: str
    category: ObservationCategory
    synthetic_location: str | None
    source_reference: str | None
    confidence: float
    verification_status: VerificationStatus
    occurred_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class HistoricalRecordListResponse(BaseModel):
    items: list[HistoricalRecordRead]


class ObservationHistoricalContextResponse(BaseModel):
    observation: VisualObservationRead
    historical_records: list[HistoricalRecordRead]


class MovementEventEvidenceObservation(BaseModel):
    id: str
    run_id: str
    source_id: str
    frame_id: str
    frame_index: int
    timestamp_seconds: float
    category: ObservationCategory
    label: str
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    verification_status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MovementEventEvidenceHistoricalRecord(BaseModel):
    id: str
    title: str
    description: str
    category: ObservationCategory
    synthetic_location: str | None
    confidence: float
    verification_status: VerificationStatus
    occurred_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MovementEventEvidenceContextResponse(BaseModel):
    event: MovementEventRead
    start_observation: MovementEventEvidenceObservation | None
    end_observation: MovementEventEvidenceObservation | None
    historical_records: list[MovementEventEvidenceHistoricalRecord]
    linked_alerts: list[AnalystAlertRead]
    safety_boundary: str = (
        "Movement evidence context is structured local evidence for human analyst review only; "
        "it does not infer hostile intent, identify or prioritize targets, assess weapons, "
        "direct autonomous action, or provide engagement or operational guidance."
    )


class IntelligenceReportEvidence(BaseModel):
    kind: Literal["observation", "historical_record", "annotation"]
    id: str
    label: str
    reference: str | None = None


class IntelligenceReportGenerate(BaseModel):
    source_id: str
    include_unverified: bool = True
    max_observations: int = Field(default=25, ge=1, le=200)
    max_historical_records: int = Field(default=10, ge=0, le=50)


class IntelligenceReportRead(BaseModel):
    id: str
    source_id: str
    title: str
    summary: str
    observed_facts: str
    historical_context: str
    review_flags: str
    uncertainty_notes: str
    evidence: list[IntelligenceReportEvidence]
    generation_method: str
    observation_count: int
    verified_observation_count: int
    historical_record_count: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IntelligenceReportListResponse(BaseModel):
    items: list[IntelligenceReportRead]


AgentDraftStatus = Literal["draft", "needs_revision", "approved", "rejected", "error"]
AgentDraftReviewStatus = Literal["pending", "approved", "rejected", "needs_revision"]


class AgentEvidenceItem(BaseModel):
    kind: Literal[
        "source",
        "observation",
        "historical_record",
        "annotation",
        "report",
        "draft",
        "movement_event",
        "analyst_alert",
    ]
    id: str
    label: str
    text: str
    reference: str | None = None


class AgentEvidencePacket(BaseModel):
    source: VideoSourceRead
    evidence: list[AgentEvidenceItem]
    constraints: dict[str, list[str]]


class AgentCitation(BaseModel):
    claim: str
    evidence_ids: list[str]


class AgentDraftGenerate(BaseModel):
    source_id: str
    base_report_id: str | None = None
    include_unverified: bool = True
    max_observations: int = Field(default=25, ge=1, le=200)
    max_historical_records: int = Field(default=10, ge=0, le=50)


class AgentDraftReviewUpdate(BaseModel):
    review_status: AgentDraftReviewStatus
    reviewed_by: str = Field(min_length=1, max_length=120)
    review_note: str | None = Field(default=None, max_length=2000)


class AgentAnalysisDraftRead(BaseModel):
    id: str
    source_id: str
    base_report_id: str | None
    prompt_version: str
    model_name: str
    status: AgentDraftStatus
    draft_summary: str
    draft_analysis: str
    observed_facts: str
    historical_context: str
    uncertainty_notes: str
    citations: list[AgentCitation]
    unsupported_claims: list[str]
    evidence: list[AgentEvidenceItem]
    review_status: AgentDraftReviewStatus
    reviewed_by: str | None
    review_note: str | None
    created_at: datetime
    reviewed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class AgentAnalysisDraftListResponse(BaseModel):
    items: list[AgentAnalysisDraftRead]


OperatorResponseStatus = Literal["answered", "refused", "needs_review"]
OperatorRequestCategory = Literal[
    "situation_explanation",
    "evidence_review",
    "review_steps",
    "response_options",
    "disallowed_operational_request",
]


class OperatorQueryCreate(BaseModel):
    source_id: str
    question: str = Field(min_length=1, max_length=2000)
    include_unverified: bool = True
    lookback_minutes: float | None = Field(default=None, gt=0, le=1440)
    max_observations: int = Field(default=25, ge=1, le=200)
    max_historical_records: int = Field(default=10, ge=0, le=50)
    max_reports: int = Field(default=3, ge=0, le=10)
    max_drafts: int = Field(default=3, ge=0, le=10)
    max_movement_events: int = Field(default=10, ge=0, le=50)
    max_alerts: int = Field(default=10, ge=0, le=50)
    alert_status: AlertStatus | None = None


class OperatorAssistantResponseRead(BaseModel):
    id: str
    source_id: str
    question: str
    status: OperatorResponseStatus
    request_category: OperatorRequestCategory
    model_name: str
    answer: str
    recommended_review_steps: list[str]
    response_options: list[str]
    uncertainty_notes: list[str]
    refusal_reason: str | None
    citations: list[AgentCitation]
    evidence: list[AgentEvidenceItem]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OperatorAssistantResponseList(BaseModel):
    items: list[OperatorAssistantResponseRead]


class AuditEventRead(BaseModel):
    id: str
    actor: str
    action: str
    resource_type: str
    resource_id: str | None
    source_id: str | None
    details: dict[str, str | int | float | bool | None]
    created_at: datetime


class AuditEventListResponse(BaseModel):
    items: list[AuditEventRead]


class EvidencePackageExport(BaseModel):
    export_version: str = "evidence_package_v1"
    interaction: OperatorAssistantResponseRead
    audit_events: list[AuditEventRead]
    safety_boundary: list[str]
    generated_at: datetime


class MetricCount(BaseModel):
    name: str
    count: int


class SystemMetricsOverview(BaseModel):
    source_count: int
    frame_count: int
    observation_count: int
    verified_observation_count: int
    rejected_observation_count: int
    needs_review_observation_count: int
    report_count: int
    agent_draft_count: int
    operator_interaction_count: int
    operator_refusal_count: int
    audit_event_count: int
    alert_count: int
    open_alert_count: int
    source_statuses: list[MetricCount]
    observation_categories: list[MetricCount]
    verification_statuses: list[MetricCount]
    operator_request_categories: list[MetricCount]
    readiness_warnings: list[str]


class DetectionRunListResponse(BaseModel):
    items: list[DetectionRunRead]


class VisualObservationListResponse(BaseModel):
    items: list[VisualObservationRead]


class ObservationCategorySummary(BaseModel):
    category: str
    count: int
    max_confidence: float


class ObservationSummaryResponse(BaseModel):
    source_id: str
    total_observations: int
    categories: list[ObservationCategorySummary]


class DetectionEvaluationVerificationCounts(BaseModel):
    unverified: int
    needs_review: int
    verified: int
    rejected: int


class DetectionEvaluationConfidenceStats(BaseModel):
    min_confidence: float | None
    max_confidence: float | None
    average_confidence: float | None


class DetectionEvaluationDetectorConfig(BaseModel):
    confidence_threshold: float | None
    frame_limit: int | None


class DetectionEvaluationReport(BaseModel):
    source_id: str
    selected_run_id: str | None
    detector_name: str | None
    detector_version: str | None
    detector_config: DetectionEvaluationDetectorConfig
    run_status: DetectionRunStatus | None
    run_last_error: str | None
    total_frames: int
    processed_frames: int
    observation_count: int
    category_counts: list["MetricCount"]
    confidence: DetectionEvaluationConfidenceStats
    verification_counts: DetectionEvaluationVerificationCounts
    review_coverage_percent: float
    low_confidence_threshold: float
    low_confidence_count: int
    confidence_bands: list["MetricCount"]
    recommended_review_steps: list[str]
    safety_boundary: str = (
        "Detector evaluation summarizes stored visual observations for human evidence review only. "
        "It does not measure ground-truth accuracy, infer hostile intent, identify targets, recommend "
        "engagement, or automate operational action."
    )


class DetectionRunActionResponse(BaseModel):
    run: DetectionRunRead
    message: str
    job: ProcessingJobRead | None = None

