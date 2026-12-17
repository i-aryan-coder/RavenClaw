import json
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.schemas import AuditEventRead


def record_audit_event(
    db: Session,
    *,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    source_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        source_id=source_id,
        details_json=json.dumps(details or {}),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def list_audit_events(
    db: Session,
    source_id: str | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    limit: int = 100,
) -> list[AuditEvent]:
    statement: Select[tuple[AuditEvent]] = (
        select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)
    )
    if source_id is not None:
        statement = statement.where(AuditEvent.source_id == source_id)
    if action is not None:
        statement = statement.where(AuditEvent.action == action)
    if resource_type is not None:
        statement = statement.where(AuditEvent.resource_type == resource_type)
    if resource_id is not None:
        statement = statement.where(AuditEvent.resource_id == resource_id)
    return list(db.scalars(statement).all())


def audit_event_to_schema(event: AuditEvent) -> AuditEventRead:
    return AuditEventRead(
        id=event.id,
        actor=event.actor,
        action=event.action,
        resource_type=event.resource_type,
        resource_id=event.resource_id,
        source_id=event.source_id,
        details=json.loads(event.details_json),
        created_at=event.created_at,
    )
