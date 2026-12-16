"""Map MVP requirements and near-term deltas to lightweight source/test evidence."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EvidenceFile:
    path: Path
    phrases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Requirement:
    name: str
    evidence: tuple[EvidenceFile, ...]
    required: bool = True


REQUIRED_REQUIREMENTS = (
    Requirement(
        "Backend app assembly registers all MVP routers under /api",
        (
            EvidenceFile(Path("backend/app/main.py"), ("video_sources_router", "detections_router", "analysis_router")),
            EvidenceFile(Path("backend/app/main.py"), ("reports_router", "agent_router", "operator_router")),
            EvidenceFile(Path("backend/app/main.py"), ("audit_router", "metrics_router", "jobs_router")),
            EvidenceFile(Path("backend/app/main.py"), ("prefix=\"/api\"",)),
        ),
    ),
    Requirement(
        "Persistence uses root SQLAlchemy metadata and string UUID IDs",
        (
            EvidenceFile(Path("backend/app/main.py"), ("Base.metadata.create_all",)),
            EvidenceFile(Path("backend/app/models.py"), ("String(36)", "new_uuid")),
            EvidenceFile(Path("backend/app/models.py"), ("VideoSource", "VisualObservation", "ProcessingJob")),
        ),
    ),
    Requirement(
        "Backend tests use in-memory SQLite and configured data roots",
        (
            EvidenceFile(Path("backend/tests/test_video_sources.py"), ("StaticPool", "frame_output_root", "data_root")),
            EvidenceFile(Path("backend/tests/test_detections.py"), ("StaticPool", "frame_output_root", "data_root")),
            EvidenceFile(Path("backend/tests/test_analysis.py"), ("StaticPool", "frame_output_root", "data_root")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("StaticPool", "frame_output_root", "data_root")),
        ),
    ),
    Requirement(
        "Phase 1 source registration and file/RTSP frame extraction",
        (
            EvidenceFile(Path("backend/app/api/video_sources.py"), ("/video-sources", "start")),
            EvidenceFile(Path("backend/app/api/video_sources.py"), ("create_processing_job", "frame_extraction")),
            EvidenceFile(Path("backend/app/api/video_sources.py"), ("/frames/latest", "get_latest_video_frame")),
            EvidenceFile(Path("backend/app/services/frame_extractor.py"), ("extract_frames_for_source", "_extract_file_frames", "_extract_rtsp_frames")),
            EvidenceFile(Path("backend/app/services/frame_extractor.py"), ("settings.data_root", "settings.frame_output_root", "request_stop")),
            EvidenceFile(Path("backend/tests/test_video_sources.py"), ("test_create_source",)),
            EvidenceFile(Path("frontend/src/components/SourceRegistrationForm.tsx"), ("Register source",)),
            EvidenceFile(Path("frontend/src/components/VideoSourceTable.tsx"), ("onStart", "onDetect")),
        ),
    ),
    Requirement(
        "Phase 2 safe baseline detections",
        (
            EvidenceFile(Path("backend/app/api/detections.py"), ("/detections",)),
            EvidenceFile(Path("backend/app/services/baseline_detector.py"), ("vehicle_like", "person_like")),
            EvidenceFile(Path("backend/tests/test_detections.py"), ("safe_observations", "unverified")),
            EvidenceFile(Path("frontend/src/components/DetectionSummaryPanel.tsx"), ("visual observations",)),
        ),
    ),
    Requirement(
        "Phase 3 dataset QA and optional YOLO boundary",
        (
            EvidenceFile(Path("tools/inspect_yolo_dataset.py"), ("YOLO", "label")),
            EvidenceFile(Path("tools/clean_yolo_dataset.py"), ("invalid label", "image-mode")),
            EvidenceFile(Path("backend/app/services/yolo_detector.py"), ("YOLO_MODEL_PATH", "error")),
            EvidenceFile(Path("backend/tests/test_yolo_dataset_cleaning.py"), ("removes_invalid_yolo_rows",)),
        ),
    ),
    Requirement(
        "Phase 4 analyst review and historical context",
        (
            EvidenceFile(Path("backend/app/api/analysis.py"), ("historical-context", "annotations")),
            EvidenceFile(Path("backend/tests/test_analysis.py"), ("test_observation_verification", "historical_context")),
            EvidenceFile(Path("frontend/src/components/AnalystReviewPanel.tsx"), ("Historical context",)),
        ),
    ),
    Requirement(
        "Phase 5 evidence-grounded reports",
        (
            EvidenceFile(Path("backend/app/api/reports.py"), ("/reports",)),
            EvidenceFile(Path("backend/app/services/report_repository.py"), ("observed_facts", "uncertainty_notes")),
            EvidenceFile(Path("backend/tests/test_analysis.py"), ("test_report_generation_is_evidence_grounded",)),
            EvidenceFile(Path("frontend/src/components/ReportPanel.tsx"), ("Generate report",)),
        ),
    ),
    Requirement(
        "Phase 6 AI drafts remain evidence bounded",
        (
            EvidenceFile(Path("backend/app/api/agent.py"), ("/drafts", "review")),
            EvidenceFile(Path("backend/app/services/report_safety.py"), ("citations", "FORBIDDEN_TERMS")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("test_agent_draft_generation_and_review", "safety_validator")),
            EvidenceFile(Path("frontend/src/components/AgentDraftPanel.tsx"), ("AI draft",)),
        ),
    ),
    Requirement(
        "Phase 7 operator assistant refuses operational requests",
        (
            EvidenceFile(Path("backend/app/api/operator.py"), ("/operator",)),
            EvidenceFile(Path("backend/app/services/operator_policy.py"), ("DISALLOWED_TERMS", "targeting")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("test_operator_assistant_refuses_operational_request", "test_operator_assistant_refuses_engagement_and_harm_requests")),
            EvidenceFile(Path("frontend/src/components/OperatorAssistantPanel.tsx"), ("Requests for targeting", "refused")),
        ),
    ),
    Requirement(
        "Phase 8 audit trail and evidence export",
        (
            EvidenceFile(Path("backend/app/api/audit.py"), ("/audit",)),
            EvidenceFile(Path("backend/app/services/audit_repository.py"), ("record_audit_event",)),
            EvidenceFile(Path("backend/app/services/operator_assistant.py"), ("build_evidence_package_export", "operator_query_answered")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("evidence_package", "audit")),
            EvidenceFile(Path("frontend/src/components/AuditTrailPanel.tsx"), ("Audit",)),
        ),
    ),
    Requirement(
        "Phase 9 evaluation metrics and readiness warnings",
        (
            EvidenceFile(Path("backend/app/api/metrics.py"), ("/metrics",)),
            EvidenceFile(Path("backend/app/services/metrics_service.py"), ("readiness_warnings",)),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("test_metrics_overview_summarizes_system_readiness",)),
            EvidenceFile(Path("frontend/src/components/SystemMetricsPanel.tsx"), ("Readiness",)),
        ),
    ),
    Requirement(
        "Phase 10 processing jobs and operations",
        (
            EvidenceFile(Path("backend/app/api/jobs.py"), ("/jobs",)),
            EvidenceFile(Path("backend/app/services/job_repository.py"), ("mark_job_running", "mark_job_completed")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("test_processing_jobs_track_workflow_progress",)),
            EvidenceFile(Path("frontend/src/components/ProcessingJobsPanel.tsx"), ("Refresh jobs", "No processing jobs")),
        ),
    ),
    Requirement(
        "Current live-source contract supports analyst-reviewed live feeds",
        (
            EvidenceFile(Path("backend/app/schemas.py"), ('Literal["file", "rtsp", "webrtc", "synthetic"]',)),
            EvidenceFile(Path("backend/app/core/config.py"), ("rtsp_reconnect_attempts", "rtsp_max_frames_per_run", "rtsp_frame_retention_hours")),
            EvidenceFile(Path("backend/app/services/frame_extractor.py"), ("source.source_type == \"rtsp\"", "rtsp_capture_factory", "rtsp_frame_retention_hours")),
            EvidenceFile(Path("frontend/src/api/videoSources.ts"), ('"rtsp"', '"webrtc"', '"synthetic"')),
            EvidenceFile(Path("frontend/src/components/SourceRegistrationForm.tsx"), ("Source type", "RTSP drone feed", "source_type: sourceType")),
        ),
    ),
    Requirement(
        "RTSP 3-5 feed live dashboard readiness",
        (
            EvidenceFile(Path("README.md"), ("RTSP", "3-5")),
            EvidenceFile(Path("backend/tests/test_video_sources.py"), ("test_create_source_accepts_five_rtsp_sources", "test_rtsp_start_samples_latest_frame_and_updates_status")),
            EvidenceFile(Path("backend/tests/test_video_sources.py"), ("test_rtsp_reconnect_limit_sets_explicit_error", "test_stop_endpoint_marks_running_rtsp_source_stopped")),
            EvidenceFile(Path("frontend/src/components/LiveFeedGrid.tsx"), ("Multi-drone feed grid", "RTSP/WebRTC", "MAX_GRID_SOURCES")),
            EvidenceFile(Path("frontend/src/pages/Dashboard.tsx"), ("LiveFeedGrid", "SourceRegistrationForm")),
        ),
    ),
    Requirement(
        "24h local retention policy",
        (
            EvidenceFile(Path("README.md"), ("24h", "retention")),
            EvidenceFile(Path("backend/app/core/config.py"), ("rtsp_frame_retention_hours: int = 24",)),
            EvidenceFile(Path("backend/app/services/frame_extractor.py"), ("prune_video_frames_older_than", "rtsp_frame_retention_hours")),
            EvidenceFile(Path("backend/app/services/video_repository.py"), ("prune_video_frames_older_than",)),
            EvidenceFile(Path("backend/tests/test_video_sources.py"), ("test_rtsp_retention_prunes_frames_older_than_24h",)),
        ),
    ),
    Requirement(
        "Movement events and tracked objects persistence",
        (
            EvidenceFile(Path("backend/app/models.py"), ("movement_events", "tracked_objects", "String(36)")),
            EvidenceFile(Path("backend/app/schemas.py"), ("MovementEvent", "TrackedObject", "movement_candidate")),
            EvidenceFile(Path("backend/app/main.py"), ("tracking_router", "prefix=\"/api\"")),
            EvidenceFile(Path("backend/app/api/tracking.py"), ("/events", "/objects", "/review")),
            EvidenceFile(Path("backend/tests/test_tracking.py"), ("movement_candidate", "movement_event_reviewed", "verification_status")),
        ),
    ),
    Requirement(
        "Local/private operator assistant boundary is enforced",
        (
            EvidenceFile(Path("backend/app/core/config.py"), ("operator_assistant_backend", "operator_assistant_local_model_url")),
            EvidenceFile(Path("backend/app/services/operator_assistant.py"), ("LOCAL_MODEL_HOSTNAMES", "_validated_local_model_base_url", "known evidence IDs", "json.loads")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("test_operator_assistant_default_backend_makes_no_model_call", "test_operator_assistant_local_backend_requires_loopback_url")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("test_operator_assistant_local_backend_requires_known_evidence_citations", "test_operator_assistant_local_backend_persists_cited_answer_and_audit")),
            EvidenceFile(Path("README.md"), ("restricted to", "http://localhost", "strict JSON citations")),
        ),
    ),
    Requirement(
        "Operator audit and evidence export remain intact",
        (
            EvidenceFile(Path("backend/app/api/operator.py"), ("record_audit_event", "evidence-package")),
            EvidenceFile(Path("backend/app/services/operator_assistant.py"), ("record_audit_event", "build_evidence_package_export")),
            EvidenceFile(Path("backend/tests/test_agent.py"), ("test_operator_assistant_audit_and_evidence_export", "operator_evidence_package_exported")),
        ),
    ),
    Requirement(
        "Dashboard live grid preserves Phase 1-10 panels",
        (
            EvidenceFile(Path("frontend/src/pages/Dashboard.tsx"), ("SourceRegistrationForm", "DetectionSummaryPanel", "AnalystReviewPanel")),
            EvidenceFile(Path("frontend/src/pages/Dashboard.tsx"), ("ReportPanel", "AgentDraftPanel", "OperatorAssistantPanel")),
            EvidenceFile(Path("frontend/src/pages/Dashboard.tsx"), ("AuditTrailPanel", "SystemMetricsPanel", "ProcessingJobsPanel")),
            EvidenceFile(Path("frontend/src/pages/Dashboard.tsx"), ("LiveFeedGrid",)),
        ),
    ),
)

REQUIREMENTS = REQUIRED_REQUIREMENTS


def read_evidence_text(path: Path) -> str | None:
    if path.is_file():
        return path.read_text(encoding="utf-8")
    if path.is_dir():
        chunks: list[str] = []
        for child in sorted(path.rglob("*")):
            if child.is_file() and child.suffix in {".md", ".py", ".ts", ".tsx", ".json"}:
                chunks.append(child.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(chunks)
    return None


def validate_requirement(root: Path, requirement: Requirement) -> list[str]:
    issues: list[str] = []
    for evidence in requirement.evidence:
        path = root / evidence.path
        text = read_evidence_text(path)
        if text is None:
            issues.append(f"missing {evidence.path}")
            continue
        for phrase in evidence.phrases:
            if phrase not in text:
                issues.append(f"{evidence.path} missing {phrase!r}")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root to scan")
    parser.add_argument(
        "--strict-upcoming",
        action="store_true",
        help="treat upcoming-delta gaps as failures instead of warnings",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    failures = 0
    warnings = 0
    for requirement in REQUIREMENTS:
        issues = validate_requirement(root, requirement)
        if not issues:
            print(f"PASS: {requirement.name}")
            continue

        if requirement.required or args.strict_upcoming:
            failures += 1
            print(f"FAIL: {requirement.name}")
        else:
            warnings += 1
            print(f"WARN: {requirement.name} pending or incomplete")
        for issue in issues:
            print(f"  - {issue}")

    if warnings:
        print(f"INFO: {warnings} upcoming MVP delta(s) are pending; use --strict-upcoming after those workstreams land.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
