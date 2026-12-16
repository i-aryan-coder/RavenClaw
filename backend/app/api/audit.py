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


@router.get("/events", response_model=AuditEventListResponse)
def get_audit_events(
    db: DbSession, source_id: str | None = None, limit: Limit = 100
) -> AuditEventListResponse:
    events = list_audit_events(db, source_id=source_id, limit=limit)
    return AuditEventListResponse(items=[audit_event_to_schema(event) for event in events])
