from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import AnalystAlert, MovementEvent, utc_now
from app.schemas import AnalystAlertRead
from app.services.audit_repository import record_audit_event

ALERT_SAFETY_BOUNDARY = (
    "Analyst alerts are evidence triage for human review only; they do not infer hostile intent, "
    "identify targets, recommend engagement, or provide operational direction."
)


def create_movement_alert(
    db: Session,
    event: MovementEvent,
    *,
    severity: str,
    analyst_name: str,
    note: str | None,
) -> AnalystAlert:
    existing_alert = get_alert_for_resource(db, "movement_event", event.id)
    if existing_alert is not None:
        return existing_alert

    alert = AnalystAlert(
        source_id=event.source_id,
        alert_type="movement_review",
        severity=severity,
        status="open",
        title="Movement candidate requires analyst review",
        summary=(
            f"Movement evidence changed from {event.start_timestamp_seconds:.2f}s to "
            f"{event.end_timestamp_seconds:.2f}s with {event.pixel_distance:.2f}px center distance. "
            "Review the linked evidence and document analyst verification before any response planning."
        ),
        evidence_resource_type="movement_event",
        evidence_resource_id=event.id,
        recommended_review_step=(
            "Inspect the source frames, verify the movement event status, and document analyst notes."
        ),
        safety_boundary=ALERT_SAFETY_BOUNDARY,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    record_audit_event(
        db,
        actor=analyst_name,
        action="analyst_alert_created",
        resource_type="analyst_alert",
        resource_id=alert.id,
        source_id=alert.source_id,
        details={
            "alert_type": alert.alert_type,
            "severity": severity,
            "evidence_resource_type": alert.evidence_resource_type,
            "evidence_resource_id": alert.evidence_resource_id,
            "note": note,
        },
    )
    return alert


def get_alert(db: Session, alert_id: str) -> AnalystAlert | None:
    return db.get(AnalystAlert, alert_id)


def get_alert_for_resource(
    db: Session, evidence_resource_type: str, evidence_resource_id: str
) -> AnalystAlert | None:
    statement: Select[tuple[AnalystAlert]] = select(AnalystAlert).where(
        AnalystAlert.evidence_resource_type == evidence_resource_type,
        AnalystAlert.evidence_resource_id == evidence_resource_id,
    )
    return db.scalars(statement).first()


def list_alerts(
    db: Session,
    *,
    source_id: str | None = None,
    status: str | None = None,
    limit: int = 100,
) -> list[AnalystAlert]:
    statement: Select[tuple[AnalystAlert]] = select(AnalystAlert)
    if source_id is not None:
        statement = statement.where(AnalystAlert.source_id == source_id)
    if status is not None:
        statement = statement.where(AnalystAlert.status == status)
    statement = statement.order_by(AnalystAlert.created_at.desc()).limit(limit)
    return list(db.scalars(statement).all())


def update_alert_status(
    db: Session,
    alert: AnalystAlert,
    *,
    status: str,
    analyst_name: str,
    note: str | None,
) -> AnalystAlert:
    alert.status = status
    alert.acknowledged_by = analyst_name
    alert.acknowledged_note = note
    if status in {"acknowledged", "resolved"}:
        alert.acknowledged_at = alert.acknowledged_at or utc_now()
    if status == "resolved":
        alert.resolved_at = utc_now()
    else:
        alert.resolved_at = None
    db.commit()
    db.refresh(alert)
    record_audit_event(
        db,
        actor=analyst_name,
        action="analyst_alert_status_updated",
        resource_type="analyst_alert",
        resource_id=alert.id,
        source_id=alert.source_id,
        details={"status": status, "note": note},
    )
    return alert


def alert_to_schema(alert: AnalystAlert) -> AnalystAlertRead:
    return AnalystAlertRead.model_validate(alert)
