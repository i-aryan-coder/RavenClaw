from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import require_api_key
from app.db.session import get_db
from app.schemas import AuditEventListResponse
from app.services.audit_repository import audit_event_to_schema, list_audit_events

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(require_api_key)])
DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=500)]
AuditFilter = Annotated[str | None, Query(min_length=1, max_length=120)]
ResourceIdFilter = Annotated[str | None, Query(min_length=1, max_length=36)]


@router.get("/events", response_model=AuditEventListResponse)
def get_audit_events(
    db: DbSession,
    source_id: ResourceIdFilter = None,
    action: AuditFilter = None,
    resource_type: AuditFilter = None,
    resource_id: ResourceIdFilter = None,
    limit: Limit = 100,
) -> AuditEventListResponse:
    events = list_audit_events(
        db,
        source_id=source_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        limit=limit,
    )
    return AuditEventListResponse(items=[audit_event_to_schema(event) for event in events])
