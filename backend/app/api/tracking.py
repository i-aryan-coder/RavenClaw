from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import (
    MovementEventActionResponse,
    MovementCandidateGenerationRequest,
    MovementCandidateGenerationResponse,
    MovementEventCreate,
    MovementEventListResponse,
    MovementEventRead,
    MovementEventReviewUpdate,
    TrackedObjectListResponse,
    VerificationStatus,
)
from app.services.tracking_repository import (
    calculate_pixel_distance,
    create_movement_event,
    generate_movement_candidates,
    get_source_movement_event,
    get_source_observation,
    list_movement_events,
    list_tracked_objects,
    movement_event_to_schema,
    observations_are_time_ordered,
    review_movement_event,
)
from app.services.video_repository import get_video_source

router = APIRouter(prefix="/video-sources/{source_id}/tracking", tags=["tracking"])
DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=500)]
LookbackMinutes = Annotated[float, Query(gt=0, le=24 * 60)]


@router.get("/objects", response_model=TrackedObjectListResponse)
def get_tracked_objects(
    source_id: str,
    db: DbSession,
    limit: Limit = 100,
) -> TrackedObjectListResponse:
    if get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    return TrackedObjectListResponse(items=list_tracked_objects(db, source_id, limit))


@router.get("/events", response_model=MovementEventListResponse)
def get_movement_events(
    source_id: str,
    db: DbSession,
    verification_status: VerificationStatus | None = None,
    lookback_minutes: LookbackMinutes | None = None,
    as_of_seconds: float | None = Query(default=None, ge=0),
    limit: Limit = 100,
) -> MovementEventListResponse:
    if get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    events = list_movement_events(
        db,
        source_id,
        verification_status=verification_status,
        lookback_minutes=lookback_minutes,
        as_of_seconds=as_of_seconds,
        limit=limit,
    )
    return MovementEventListResponse(
        items=[movement_event_to_schema(event) for event in events]
    )


@router.post(
    "/events",
    response_model=MovementEventActionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_movement_event(
    source_id: str,
    payload: MovementEventCreate,
    db: DbSession,
) -> MovementEventActionResponse:
    if get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    start_observation = get_source_observation(db, source_id, payload.start_observation_id)
    end_observation = get_source_observation(db, source_id, payload.end_observation_id)
    if start_observation is None or end_observation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movement event observations not found for this source.",
        )
    if not observations_are_time_ordered(start_observation, end_observation):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="End observation must be at or after the start observation timestamp.",
        )
    pixel_distance = calculate_pixel_distance(start_observation, end_observation)
    if pixel_distance < payload.min_pixel_distance:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Movement candidate is below the requested minimum pixel distance.",
        )
    event = create_movement_event(db, source_id, payload, start_observation, end_observation)
    return MovementEventActionResponse(
        event=movement_event_to_schema(event),
        message="Movement candidate created for human analyst review.",
    )


@router.post("/events/generate", response_model=MovementCandidateGenerationResponse)
def post_generate_movement_candidates(
    source_id: str,
    payload: MovementCandidateGenerationRequest,
    db: DbSession,
) -> MovementCandidateGenerationResponse:
    if get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    events, reused_count, skipped_count = generate_movement_candidates(
        db,
        source_id,
        lookback_minutes=payload.lookback_minutes,
        max_candidates=payload.max_candidates,
        max_pair_gap_seconds=payload.max_pair_gap_seconds,
        min_pixel_distance=payload.min_pixel_distance,
        min_confidence=payload.min_confidence,
    )
    return MovementCandidateGenerationResponse(
        created_count=max(len(events) - reused_count, 0),
        reused_count=reused_count,
        skipped_count=skipped_count,
        items=[movement_event_to_schema(event) for event in events],
    )


@router.get("/events/{event_id}", response_model=MovementEventRead)
def get_movement_event_detail(source_id: str, event_id: str, db: DbSession) -> MovementEventRead:
    if get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    event = get_source_movement_event(db, source_id, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Movement event not found."
        )
    return movement_event_to_schema(event)


@router.patch("/events/{event_id}/review", response_model=MovementEventActionResponse)
def patch_movement_event_review(
    source_id: str,
    event_id: str,
    payload: MovementEventReviewUpdate,
    db: DbSession,
) -> MovementEventActionResponse:
    if get_video_source(db, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    event = get_source_movement_event(db, source_id, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Movement event not found."
        )
    reviewed_event = review_movement_event(
        db,
        event,
        verification_status=payload.verification_status,
        analyst_name=payload.analyst_name,
        note=payload.note,
    )
    return MovementEventActionResponse(
        event=movement_event_to_schema(reviewed_event),
        message="Movement candidate review updated.",
    )
