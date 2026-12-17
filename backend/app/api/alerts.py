from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_api_key
from app.db.session import get_db
from app.schemas import (
    AnalystAlertActionResponse,
    AnalystAlertListResponse,
    AnalystAlertRead,
    AnalystAlertUpdate,
    MovementAlertCreate,
)
from app.services.alert_repository import (
    alert_to_schema,
    create_movement_alert,
    get_alert,
    list_alerts,
    update_alert_status,
)
from app.services.tracking_repository import get_source_movement_event
from app.services.video_repository import get_video_source

router = APIRouter(prefix="/alerts", tags=["alerts"], dependencies=[Depends(require_api_key)])
DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=200)]
AlertStatusFilter = Annotated[Literal["open", "acknowledged", "resolved"] | None, Query(alias="status")]


@router.get("", response_model=AnalystAlertListResponse)
def get_alerts(
    db: DbSession,
    source_id: str | None = None,
    status_filter: AlertStatusFilter = None,
    limit: Limit = 100,
) -> AnalystAlertListResponse:
    if source_id is not None and get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    alerts = list_alerts(db, source_id=source_id, status=status_filter, limit=limit)
    return AnalystAlertListResponse(items=[alert_to_schema(alert) for alert in alerts])


@router.post(
    "/movement-events/{source_id}/{event_id}",
    response_model=AnalystAlertActionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_movement_alert(
    source_id: str,
    event_id: str,
    db: DbSession,
    payload: MovementAlertCreate = Body(default_factory=MovementAlertCreate),
) -> AnalystAlertActionResponse:
    if get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    event = get_source_movement_event(db, source_id, event_id)
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movement event not found.")
    alert = create_movement_alert(
        db,
        event,
        severity=payload.severity,
        analyst_name=payload.analyst_name,
        note=payload.note,
    )
    return AnalystAlertActionResponse(
        alert=alert_to_schema(alert),
        message="Movement candidate alert created for human analyst review.",
    )


@router.get("/{alert_id}", response_model=AnalystAlertRead)
def get_alert_detail(alert_id: str, db: DbSession) -> AnalystAlertRead:
    alert = get_alert(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return alert_to_schema(alert)


@router.patch("/{alert_id}", response_model=AnalystAlertActionResponse)
def patch_alert(
    alert_id: str,
    payload: AnalystAlertUpdate,
    db: DbSession,
) -> AnalystAlertActionResponse:
    alert = get_alert(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    updated_alert = update_alert_status(
        db,
        alert,
        status=payload.status,
        analyst_name=payload.analyst_name,
        note=payload.note,
    )
    return AnalystAlertActionResponse(
        alert=alert_to_schema(updated_alert),
        message="Analyst alert status updated.",
    )
