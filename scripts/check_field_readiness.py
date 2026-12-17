"""Check lightweight field-readiness evidence without running heavy services."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Probe:
    path: Path
    phrases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Check:
    name: str
    probes: tuple[Probe, ...]
    warn_only: bool = False
    any_of: bool = False
    missing_message: str | None = None


CHECKS = (
    Check(
        "Production env template and config hardening are documented/tested",
        (
            Probe(
                Path("backend/.env.production.example"),
                ("APP_ENV=production", "DATABASE_URL=postgresql+psycopg", "BACKEND_CORS_ORIGINS", "API_ACCESS_TOKEN"),
            ),
            Probe(
                Path("backend/.env.production.example"),
                ("RTSP_RECONNECT_ATTEMPTS", "RTSP_MAX_FRAMES_PER_RUN", "RTSP_FRAME_RETENTION_HOURS=24"),
            ),
            Probe(
                Path("backend/app/core/config.py"),
                (
                    "validate_production_settings",
                    "BACKEND_CORS_ORIGINS cannot contain '*'",
                    "API_ACCESS_TOKEN must be at least 32 characters",
                ),
            ),
            Probe(
                Path("backend/tests/test_config.py"),
                ("test_production_requires_strong_api_token", "test_production_rejects_wildcard_cors"),
            ),
        ),
    ),
    Check(
        "Database migration readiness has an explicit migration flow",
        (
            Probe(Path("backend/alembic.ini"), ("script_location = alembic",)),
            Probe(Path("backend/alembic/env.py"), ("target_metadata = Base.metadata", "settings.database_url")),
            Probe(Path("backend/alembic/versions/202512170001_initial_schema.py"), ("revision: str = \"202512170001\"", "video_sources", "processing_jobs")),
            Probe(Path("docker-compose.prod.yml"), ("backend-migrate", "alembic upgrade head")),
            Probe(Path("README.md"), ("docker compose -f docker-compose.prod.yml --profile migration run --rm backend-migrate", "Production database migrations")),
        ),
    ),
    Check(
        "Browser E2E smoke is automated",
        (
            Probe(Path("frontend/package.json"), ("@playwright/test", "test:e2e")),
            Probe(Path("frontend/playwright.config.ts"), ("webServer", "Desktop Chrome")),
            Probe(Path("frontend/e2e/dashboard-smoke.spec.ts"), ("dashboard production smoke", "mockBackend")),
        ),
        warn_only=True,
        missing_message=(
            "No deterministic browser E2E smoke detected; keep browser smoke manual unless dependency approval is granted."
        ),
    ),
    Check(
        "Multi-RTSP smoke is deterministic and camera-free",
        (
            Probe(Path("backend/app/services/frame_extractor.py"), ("RtspCapture", "rtsp_capture_factory", "rtsp_reconnect_attempts")),
            Probe(
                Path("backend/app/services/frame_extractor.py"),
                ("rtsp_max_frames_per_run", "rtsp_frame_retention_hours", "prune_video_frames_older_than"),
            ),
            Probe(Path("backend/tests/test_video_sources.py"), ("test_create_source_accepts_five_rtsp_sources", "FakeRtspCapture")),
            Probe(
                Path("backend/tests/test_video_sources.py"),
                ("test_rtsp_start_samples_latest_frame_and_updates_status", 'monkeypatch.setattr(frame_extractor, "rtsp_capture_factory"'),
            ),
            Probe(
                Path("backend/tests/test_video_sources.py"),
                ("test_rtsp_reconnect_limit_sets_explicit_error", "test_stop_endpoint_marks_running_rtsp_source_stopped"),
            ),
            Probe(
                Path("backend/tests/test_video_sources.py"),
                ("test_rtsp_retention_prunes_frames_older_than_24h", "stale_path.exists() is False"),
            ),
        ),
    ),
    Check(
        "RTSP runtime source configuration is env-only and redacted",
        (
            Probe(Path("backend/.env.production.example"), ("RTSP_SOURCES_JSON=",)),
            Probe(
                Path("backend/app/api/runtime.py"),
                ("/rtsp-sources/preview", "/rtsp-sources/import", "require_api_key", "rtsp_sources_json"),
            ),
            Probe(
                Path("backend/app/services/rtsp_runtime_config.py"),
                ("build_rtsp_runtime_preview", "import_rtsp_runtime_sources", "<redacted>", "RTSP_SOURCES_JSON"),
            ),
            Probe(
                Path("backend/tests/test_rtsp_runtime_config.py"),
                ("test_rtsp_runtime_import_creates_sources_without_leaking_tokens", "test_rtsp_runtime_import_refuses_to_update_running_sources"),
            ),
            Probe(Path("README.md"), ("RTSP_SOURCES_JSON", "rtsp-sources/preview", "rtsp-sources/import")),
        ),
    ),
    Check(
        "Video source health contract exposes frame recency and stale state",
        (
            Probe(
                Path("backend/app/schemas.py"),
                ("SourceHealthStatus", "latest_frame_at", "seconds_since_latest_frame"),
            ),
            Probe(
                Path("backend/app/services/video_repository.py"),
                ("STALE_FRAME_SECONDS", "source_to_schema", "_derive_source_health"),
            ),
            Probe(
                Path("backend/tests/test_video_sources.py"),
                (
                    "test_video_source_read_includes_pending_health_contract",
                    "test_video_source_health_reflects_latest_frame_recency",
                    "test_video_source_health_reports_terminal_states",
                ),
            ),
        ),
    ),
    Check(
        "Multi-feed start/stop workflow is wired through backend and dashboard",
        (
            Probe(
                Path("backend/app/api/video_sources.py"),
                ("/multi-feed/start", "/multi-feed/stop", "/multi-feed/health", "MultiFeedActionResponse"),
            ),
            Probe(
                Path("backend/tests/test_video_sources.py"),
                (
                    "test_multi_feed_start_queues_rtsp_sources",
                    "test_multi_feed_stop_marks_running_rtsp_sources_stopped",
                    "test_multi_feed_health_summarizes_stream_sources",
                ),
            ),
            Probe(
                Path("frontend/src/components/LiveFeedGrid.tsx"),
                ("Start visible feeds", "Stop running feeds", "Multi-feed workflow"),
            ),
            Probe(
                Path("frontend/e2e/dashboard-smoke.spec.ts"),
                ("multi-feed/start", "Started 3 of 3 visible feeds", "Stopped 5 of 5 visible feeds"),
            ),
            Probe(Path("README.md"), ("Start visible feeds", "multi-feed/health", "per-source results")),
        ),
    ),
    Check(
        "24-hour rolling frame retention cleanup is schedulable and auditable",
        (
            Probe(
                Path("backend/app/services/retention_cleanup.py"),
                ("frame_retention_cleanup", "run_retention_cleanup", "record_audit_event"),
            ),
            Probe(
                Path("backend/app/api/maintenance.py"),
                ("/retention/cleanup", "require_api_key", "RetentionCleanupResponse"),
            ),
            Probe(
                Path("backend/app/retention_worker.py"),
                ("retention_cleanup_interval_seconds", "run_retention_cleanup", "run_forever"),
            ),
            Probe(
                Path("backend/tests/test_retention_cleanup.py"),
                (
                    "test_retention_cleanup_prunes_old_frames_and_files",
                    "test_retention_cleanup_endpoint_requires_api_key",
                    "test_retention_cleanup_limits_to_selected_sources",
                ),
            ),
            Probe(
                Path("docker-compose.prod.yml"),
                ("backend-retention-worker", "RETENTION_CLEANUP_INTERVAL_SECONDS", "python -m app.retention_worker"),
            ),
            Probe(
                Path("README.md"),
                ("24-hour rolling frame retention cleanup", "api/maintenance/retention/cleanup", "frame_retention_cleanup"),
            ),
        ),
    ),
    Check(
        "Movement review UI displays backend quality metadata",
        (
            Probe(
                Path("frontend/src/api/videoSources.ts"),
                ("confidence_delta", "quality_score", "quality_note"),
            ),
            Probe(
                Path("frontend/src/components/MovementEventsPanel.tsx"),
                ("Quality score", "Confidence delta", "Quality note"),
            ),
        ),
    ),
    Check(
        "Evidence-bounded analyst alerts are wired through backend and dashboard",
        (
            Probe(
                Path("backend/app/api/alerts.py"),
                ("/movement-events/{source_id}/{event_id}", "require_api_key", "MovementAlertCreate"),
            ),
            Probe(
                Path("backend/app/services/alert_repository.py"),
                ("Analyst alerts are evidence triage", "analyst_alert_created", "analyst verification"),
            ),
            Probe(
                Path("backend/tests/test_alerts.py"),
                ("test_movement_alert_creation_is_evidence_scoped_and_audited", "test_alert_status_update_records_acknowledgement_resolution_and_metrics"),
            ),
            Probe(
                Path("frontend/src/components/AnalystAlertsPanel.tsx"),
                ("Create alert from movement evidence", "evidence triage for human review only"),
            ),
            Probe(
                Path("frontend/e2e/dashboard-smoke.spec.ts"),
                ("Phase 4C evidence-bounded analyst alerts", "Movement event needs analyst review"),
            ),
        ),
    ),
    Check(
        "Temporal movement and alert evidence is available to operator questions",
        (
            Probe(
                Path("backend/app/schemas.py"),
                ("lookback_minutes", "max_movement_events", "alert_status"),
            ),
            Probe(
                Path("backend/app/services/operator_assistant.py"),
                ("movement_event", "analyst_alert", "list_movement_events", "list_alerts"),
            ),
            Probe(
                Path("backend/tests/test_agent.py"),
                (
                    "test_operator_assistant_answers_temporal_movement_and_alert_question",
                    "test_operator_assistant_refuses_operational_temporal_question",
                ),
            ),
            Probe(
                Path("frontend/src/components/OperatorAssistantPanel.tsx"),
                ("Temporal window (minutes)", "Use 30-minute movement preset", "alert_status"),
            ),
            Probe(
                Path("README.md"),
                ("lookback_minutes", "movement candidates", "linked analyst alerts"),
            ),
        ),
    ),
    Check(
        "Verification and evidence-package audit workflow is filterable",
        (
            Probe(
                Path("backend/app/services/analysis_repository.py"),
                ("observation_verification_updated", "observation_annotation_created"),
            ),
            Probe(Path("backend/app/services/intelligence_agent.py"), ("agent_draft_reviewed",)),
            Probe(
                Path("backend/app/api/audit.py"),
                ("action", "resource_type", "resource_id", "list_audit_events"),
            ),
            Probe(Path("backend/app/schemas.py"), ("audit_events: list[AuditEventRead]",)),
            Probe(
                Path("frontend/src/components/AuditTrailPanel.tsx"),
                ("Audit action filter", "Audit resource type filter", "Audit resource id filter"),
            ),
            Probe(
                Path("backend/tests/test_analysis.py"),
                ("observation_verification_updated", "observation_annotation_created"),
            ),
            Probe(Path("backend/tests/test_agent.py"), ("agent_draft_reviewed", "export_actions")),
            Probe(Path("README.md"), ("observation verification", "recent source audit events")),
        ),
    ),
    Check(
        "Production runbook and full local smoke are executable",
        (
            Probe(
                Path("scripts/run_local_production_smoke.py"),
                (
                    "--preflight-only",
                    "run_production_stack",
                    "run_http_smoke",
                    "run_browser_smoke",
                    "safe_env_snapshot",
                ),
            ),
            Probe(
                Path("backend/tests/test_production_smoke.py"),
                (
                    "test_preflight_allows_missing_runtime_secrets",
                    "test_full_smoke_requires_runtime_secrets",
                    "test_safe_env_snapshot_redacts_sensitive_values",
                ),
            ),
            Probe(
                Path("README.md"),
                (
                    "Full local production smoke sequence",
                    "scripts\\run_local_production_smoke.py",
                    "--preflight-only",
                ),
            ),
        ),
    ),
    Check(
        "Docker production smoke is repeatable from static configuration",
        (
            Probe(Path("docker-compose.prod.yml"), ("postgres", "redis", "backend", "frontend")),
            Probe(Path("docker-compose.prod.yml"), ("APP_ENV: production", "FRAME_OUTPUT_ROOT: /data/frames", "condition: service_healthy")),
            Probe(Path("docker-compose.prod.yml"), ("${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD for production}", "./data:/data")),
            Probe(Path("backend/Dockerfile"), ("FROM python:3.11-slim", "HEALTHCHECK", "/health/live")),
            Probe(Path("frontend/Dockerfile"), ("nginx:1.27-alpine", "HEALTHCHECK")),
            Probe(Path("frontend/nginx.conf"), ("location /api/", "proxy_pass http://backend:8000/api/", "try_files $uri $uri/ /index.html")),
        ),
    ),
    Check(
        "Health readiness/liveness behavior is covered",
        (
            Probe(Path("backend/app/api/health.py"), ("/health/live", "/health/ready", "check_database")),
            Probe(
                Path("backend/tests/test_health.py"),
                ("test_liveness_does_not_require_database", "test_readiness_returns_unavailable_when_database_unavailable"),
            ),
        ),
    ),
    Check(
        "Safety-boundary regressions cover operator and movement workflows",
        (
            Probe(Path("backend/app/services/tracking_repository.py"), ("Movement candidate", "temporal evidence", "does not infer hostile intent")),
            Probe(Path("backend/tests/test_tracking.py"), ("does not infer hostile intent", "attack", "engage", "neutralize")),
            Probe(
                Path("backend/tests/test_agent.py"),
                ("test_operator_assistant_refuses_operational_request", "test_operator_assistant_refuses_engagement_and_harm_requests"),
            ),
        ),
    ),
)


def read_text(root: Path, relative_path: Path) -> str | None:
    path = root / relative_path
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def probe_matches(root: Path, probe: Probe) -> tuple[bool, list[str]]:
    text = read_text(root, probe.path)
    if text is None:
        return False, [f"missing {probe.path}"]
    missing = [phrase for phrase in probe.phrases if phrase not in text]
    return not missing, [f"{probe.path} missing {phrase!r}" for phrase in missing]


def validate_check(root: Path, check: Check) -> tuple[bool, list[str]]:
    all_issues: list[str] = []
    matched_count = 0
    for probe in check.probes:
        matched, issues = probe_matches(root, probe)
        if matched:
            matched_count += 1
            if check.any_of:
                return True, []
            continue
        all_issues.extend(issues)

    if matched_count == len(check.probes):
        return True, []
    if check.any_of and matched_count:
        return True, []
    if check.missing_message:
        return False, [check.missing_message]
    return False, all_issues


def emit_json(results: list[dict[str, object]]) -> None:
    print(json.dumps({"results": results}, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root to scan")
    parser.add_argument("--json", action="store_true", help="emit machine-readable results")
    args = parser.parse_args()

    root = args.root.resolve()
    failures = 0
    results: list[dict[str, object]] = []
    for check in CHECKS:
        passed, issues = validate_check(root, check)
        status = "PASS" if passed else "WARN" if check.warn_only else "FAIL"
        if status == "FAIL":
            failures += 1
        results.append({"status": status, "name": check.name, "issues": issues})

    if args.json:
        emit_json(results)
    else:
        for result in results:
            print(f"{result['status']}: {result['name']}")
            for issue in result["issues"]:
                print(f"  - {issue}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
