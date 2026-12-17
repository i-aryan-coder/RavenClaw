from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import (
    AgentAnalysisDraft,
    AnalystAlert,
    AuditEvent,
    IntelligenceReport,
    OperatorAssistantInteraction,
    VideoFrame,
    VideoSource,
    VisualObservation,
)
from app.schemas import MetricCount, SystemMetricsOverview


def build_system_metrics_overview(db: Session) -> SystemMetricsOverview:
    source_count = _count_rows(db, VideoSource.id)
    frame_count = _count_rows(db, VideoFrame.id)
    observation_count = _count_rows(db, VisualObservation.id)
    verified_count = _count_filtered(
        db, VisualObservation.id, VisualObservation.verification_status == "verified"
    )
    rejected_count = _count_filtered(
        db, VisualObservation.id, VisualObservation.verification_status == "rejected"
    )
    needs_review_count = _count_filtered(
        db, VisualObservation.id, VisualObservation.verification_status == "needs_review"
    )
    report_count = _count_rows(db, IntelligenceReport.id)
    draft_count = _count_rows(db, AgentAnalysisDraft.id)
    operator_count = _count_rows(db, OperatorAssistantInteraction.id)
    refusal_count = _count_filtered(
        db, OperatorAssistantInteraction.id, OperatorAssistantInteraction.status == "refused"
    )
    audit_count = _count_rows(db, AuditEvent.id)
    alert_count = _count_rows(db, AnalystAlert.id)
    open_alert_count = _count_filtered(db, AnalystAlert.id, AnalystAlert.status == "open")

    return SystemMetricsOverview(
        source_count=source_count,
        frame_count=frame_count,
        observation_count=observation_count,
        verified_observation_count=verified_count,
        rejected_observation_count=rejected_count,
        needs_review_observation_count=needs_review_count,
        report_count=report_count,
        agent_draft_count=draft_count,
        operator_interaction_count=operator_count,
        operator_refusal_count=refusal_count,
        audit_event_count=audit_count,
        alert_count=alert_count,
        open_alert_count=open_alert_count,
        source_statuses=_group_counts(db, VideoSource.status),
        observation_categories=_group_counts(db, VisualObservation.category),
        verification_statuses=_group_counts(db, VisualObservation.verification_status),
        operator_request_categories=_group_counts(
            db, OperatorAssistantInteraction.request_category
        ),
        readiness_warnings=_build_readiness_warnings(
            source_count=source_count,
            frame_count=frame_count,
            observation_count=observation_count,
            verified_count=verified_count,
            needs_review_count=needs_review_count,
            report_count=report_count,
            operator_count=operator_count,
            audit_count=audit_count,
            open_alert_count=open_alert_count,
        ),
    )


def _count_rows(db: Session, column: object) -> int:
    return int(db.scalar(select(func.count(column))) or 0)


def _count_filtered(db: Session, column: object, condition: object) -> int:
    return int(db.scalar(select(func.count(column)).where(condition)) or 0)


def _group_counts(db: Session, column: object) -> list[MetricCount]:
    statement: Select[tuple[str, int]] = (
        select(column, func.count()).group_by(column).order_by(func.count().desc())
    )
    return [MetricCount(name=str(name), count=int(count)) for name, count in db.execute(statement)]


def _build_readiness_warnings(
    *,
    source_count: int,
    frame_count: int,
    observation_count: int,
    verified_count: int,
    needs_review_count: int,
    report_count: int,
    operator_count: int,
    audit_count: int,
    open_alert_count: int,
) -> list[str]:
    warnings: list[str] = []
    if source_count == 0:
        warnings.append("No video sources have been registered.")
    if frame_count == 0:
        warnings.append("No frames have been extracted for evaluation.")
    if observation_count == 0:
        warnings.append("No visual observations are available for analyst review.")
    if observation_count > 0 and verified_count == 0:
        warnings.append("No observations have been verified by an analyst.")
    if needs_review_count > 0:
        warnings.append("Some observations still require analyst review.")
    if report_count == 0:
        warnings.append("No evidence-grounded reports have been generated.")
    if operator_count == 0:
        warnings.append("No operator assistant interactions have been recorded.")
    if audit_count == 0:
        warnings.append("No audit events have been recorded.")
    if open_alert_count > 0:
        warnings.append("Some analyst alerts remain open for human review.")
    return warnings
