from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import (
    AnalystAnnotationCreate,
    AnalystAnnotationListResponse,
    AnalystAnnotationRead,
    HistoricalRecordCreate,
    HistoricalRecordListResponse,
    HistoricalRecordRead,
    ObservationCategory,
    ObservationHistoricalContextResponse,
    ObservationVerificationUpdate,
    VisualObservationListResponse,
    VisualObservationRead,
)
from app.services.analysis_repository import (
    create_annotation,
    create_historical_record,
    find_historical_context,
    get_observation,
    list_annotations,
    list_historical_records,
    list_recent_observations,
    update_observation_verification,
)

router = APIRouter(tags=["analysis"])
DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=500)]


@router.get("/observations", response_model=VisualObservationListResponse)
def get_recent_observations(db: DbSession, limit: Limit = 100) -> VisualObservationListResponse:
    return VisualObservationListResponse(items=list_recent_observations(db, limit))


@router.patch("/observations/{observation_id}", response_model=VisualObservationRead)
def patch_observation_verification(
    observation_id: str,
    payload: ObservationVerificationUpdate,
    db: DbSession,
) -> VisualObservationRead:
    observation = get_observation(db, observation_id)
    if observation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Observation not found.")
    return update_observation_verification(db, observation, payload.verification_status)


@router.post(
    "/observations/{observation_id}/annotations",
    response_model=AnalystAnnotationRead,
    status_code=status.HTTP_201_CREATED,
)
def post_annotation(
    observation_id: str,
    payload: AnalystAnnotationCreate,
    db: DbSession,
) -> AnalystAnnotationRead:
    if get_observation(db, observation_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Observation not found.")
    return create_annotation(db, observation_id, payload)


@router.get(
    "/observations/{observation_id}/annotations",
    response_model=AnalystAnnotationListResponse,
)
def get_annotations(observation_id: str, db: DbSession) -> AnalystAnnotationListResponse:
    if get_observation(db, observation_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Observation not found.")
    return AnalystAnnotationListResponse(items=list_annotations(db, observation_id))


@router.get(
    "/observations/{observation_id}/historical-context",
    response_model=ObservationHistoricalContextResponse,
)
def get_observation_historical_context(
    observation_id: str,
    db: DbSession,
    limit: Limit = 5,
) -> ObservationHistoricalContextResponse:
    observation = get_observation(db, observation_id)
    if observation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Observation not found.")
    return ObservationHistoricalContextResponse(
        observation=observation,
        historical_records=find_historical_context(db, observation, limit),
    )


@router.post(
    "/historical-records",
    response_model=HistoricalRecordRead,
    status_code=status.HTTP_201_CREATED,
)
def post_historical_record(
    payload: HistoricalRecordCreate,
    db: DbSession,
) -> HistoricalRecordRead:
    return create_historical_record(db, payload)


@router.get("/historical-records", response_model=HistoricalRecordListResponse)
def get_historical_records(
    db: DbSession,
    category: ObservationCategory | None = None,
    limit: Limit = 100,
) -> HistoricalRecordListResponse:
    return HistoricalRecordListResponse(items=list_historical_records(db, category, limit))
