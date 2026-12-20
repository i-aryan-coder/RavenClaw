import json
from math import hypot
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.models import AnalystAlert, HistoricalRecord, MovementEvent, TrackedObject, VisualObservation, utc_now
from app.schemas import MovementEventCreate, MovementEventRead
from app.services.audit_repository import record_audit_event


def get_source_observation(
    db: Session, source_id: str, observation_id: str
) -> VisualObservation | None:
    statement: Select[tuple[VisualObservation]] = select(VisualObservation).where(
        VisualObservation.id == observation_id,
        VisualObservation.source_id == source_id,
    )
    return db.scalars(statement).one_or_none()


def list_tracked_objects(
    db: Session, source_id: str, limit: int = 100
) -> list[TrackedObject]:
    statement: Select[tuple[TrackedObject]] = (
        select(TrackedObject)
        .where(TrackedObject.source_id == source_id)
        .order_by(TrackedObject.updated_at.desc(), TrackedObject.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def get_source_movement_event(
    db: Session, source_id: str, event_id: str
) -> MovementEvent | None:
    statement: Select[tuple[MovementEvent]] = (
        select(MovementEvent)
        .where(MovementEvent.id == event_id, MovementEvent.source_id == source_id)
        .options(*_event_options())
    )
    return db.scalars(statement).one_or_none()


def list_movement_events(
    db: Session,
    source_id: str,
    *,
    verification_status: str | None = None,
    lookback_minutes: float | None = None,
    as_of_seconds: float | None = None,
    limit: int = 100,
) -> list[MovementEvent]:
    statement: Select[tuple[MovementEvent]] = select(MovementEvent).where(
        MovementEvent.source_id == source_id
    )
    if verification_status is not None:
        statement = statement.where(MovementEvent.verification_status == verification_status)
    if lookback_minutes is not None:
        latest_seconds = as_of_seconds
        if latest_seconds is None:
            latest_seconds = db.scalar(
                select(func.max(MovementEvent.end_timestamp_seconds)).where(
                    MovementEvent.source_id == source_id
                )
            )
        if latest_seconds is None:
            return []
        statement = statement.where(
            MovementEvent.end_timestamp_seconds >= float(latest_seconds) - lookback_minutes * 60,
            MovementEvent.end_timestamp_seconds <= float(latest_seconds),
        )
    statement = (
        statement.order_by(
            MovementEvent.end_timestamp_seconds.desc(), MovementEvent.created_at.desc()
        )
        .limit(limit)
        .options(*_event_options())
    )
    return list(db.scalars(statement).all())


def create_movement_event(
    db: Session,
    source_id: str,
    payload: MovementEventCreate,
    start_observation: VisualObservation,
    end_observation: VisualObservation,
) -> MovementEvent:
    existing_event = _get_existing_movement_event(
        db, source_id, start_observation.id, end_observation.id
    )
    if existing_event is not None:
        return existing_event

    pixel_distance = calculate_pixel_distance(start_observation, end_observation)
    confidence_delta = abs(end_observation.confidence - start_observation.confidence)
    quality_score = min(start_observation.confidence, end_observation.confidence)
    quality_note = _quality_note(start_observation, end_observation, quality_score)
    tracked_object = _get_or_create_tracked_object(
        db, source_id, start_observation, end_observation
    )
    summary = payload.summary or _movement_summary(
        start_observation, end_observation, pixel_distance
    )
    event = MovementEvent(
        source_id=source_id,
        tracked_object_id=tracked_object.id,
        start_observation_id=start_observation.id,
        end_observation_id=end_observation.id,
        start_timestamp_seconds=start_observation.timestamp_seconds,
        end_timestamp_seconds=end_observation.timestamp_seconds,
        category=end_observation.category,
        event_type=payload.event_type,
        pixel_distance=pixel_distance,
        confidence_delta=confidence_delta,
        quality_score=quality_score,
        quality_note=quality_note,
        bbox_delta_json=json.dumps(_bbox_delta(start_observation, end_observation)),
        summary=summary,
        verification_status="unverified",
        review_note=payload.note,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def generate_movement_candidates(
    db: Session,
    source_id: str,
    *,
    lookback_minutes: float,
    max_candidates: int,
    max_pair_gap_seconds: float,
    min_pixel_distance: float,
    min_confidence: float,
) -> tuple[list[MovementEvent], int, int]:
    latest_seconds = db.scalar(
        select(func.max(VisualObservation.timestamp_seconds)).where(
            VisualObservation.source_id == source_id
        )
    )
    if latest_seconds is None:
        return [], 0, 0

    earliest_seconds = float(latest_seconds) - lookback_minutes * 60
    statement: Select[tuple[VisualObservation]] = (
        select(VisualObservation)
        .where(
            VisualObservation.source_id == source_id,
            VisualObservation.timestamp_seconds >= earliest_seconds,
            VisualObservation.confidence >= min_confidence,
        )
        .order_by(
            VisualObservation.category.asc(),
            VisualObservation.label.asc(),
            VisualObservation.timestamp_seconds.asc(),
            VisualObservation.confidence.desc(),
        )
    )
    observations = list(db.scalars(statement).all())
    latest_by_identity: dict[tuple[str, str], VisualObservation] = {}
    events: list[MovementEvent] = []
    reused_count = 0
    skipped_count = 0

    for observation in observations:
        identity = (observation.category, observation.label)
        previous = latest_by_identity.get(identity)
        latest_by_identity[identity] = observation
        if previous is None:
            skipped_count += 1
            continue
        if observation.timestamp_seconds - previous.timestamp_seconds > max_pair_gap_seconds:
            skipped_count += 1
            continue
        distance = calculate_pixel_distance(previous, observation)
        if distance < min_pixel_distance:
            skipped_count += 1
            continue
        existing = _get_existing_movement_event(db, source_id, previous.id, observation.id)
        if existing is not None:
            events.append(existing)
            reused_count += 1
        else:
            event = create_movement_event(
                db,
                source_id,
                MovementEventCreate(
                    start_observation_id=previous.id,
                    end_observation_id=observation.id,
                    min_pixel_distance=min_pixel_distance,
                ),
                previous,
                observation,
            )
            events.append(event)
        if len(events) >= max_candidates:
            break

    return events, reused_count, skipped_count


def review_movement_event(
    db: Session,
    event: MovementEvent,
    *,
    verification_status: str,
    analyst_name: str,
    note: str | None,
) -> MovementEvent:
    event.verification_status = verification_status
    event.reviewed_by = analyst_name
    event.review_note = note
    event.reviewed_at = utc_now()
    db.commit()
    db.refresh(event)
    record_audit_event(
        db,
        actor=analyst_name,
        action="movement_event_reviewed",
        resource_type="movement_event",
        resource_id=event.id,
        source_id=event.source_id,
        details={
            "verification_status": verification_status,
            "analyst_name": analyst_name,
            "note": note,
        },
    )
    refreshed = get_source_movement_event(db, event.source_id, event.id)
    if refreshed is None:
        raise RuntimeError("Movement event disappeared after review update.")
    return refreshed


def movement_event_to_schema(event: MovementEvent) -> MovementEventRead:
    bbox_delta = json.loads(event.bbox_delta_json)
    return MovementEventRead(
        id=event.id,
        source_id=event.source_id,
        tracked_object_id=event.tracked_object_id,
        start_observation_id=event.start_observation_id,
        end_observation_id=event.end_observation_id,
        start_timestamp_seconds=event.start_timestamp_seconds,
        end_timestamp_seconds=event.end_timestamp_seconds,
        category=event.category,
        event_type=event.event_type,
        pixel_distance=event.pixel_distance,
        confidence_delta=event.confidence_delta,
        quality_score=event.quality_score,
        quality_note=event.quality_note,
        bbox_delta={key: float(value) for key, value in bbox_delta.items()},
        summary=event.summary,
        verification_status=event.verification_status,
        reviewed_by=event.reviewed_by,
        review_note=event.review_note,
        created_at=event.created_at,
        reviewed_at=event.reviewed_at,
    )


def list_movement_event_historical_records(
    db: Session, event: MovementEvent, *, limit: int = 10
) -> list[HistoricalRecord]:
    categories = {
        category
        for category in (
            event.category,
            event.start_observation.category if event.start_observation is not None else None,
            event.end_observation.category if event.end_observation is not None else None,
        )
        if category is not None
    }
    if not categories:
        return []
    statement: Select[tuple[HistoricalRecord]] = (
        select(HistoricalRecord)
        .where(HistoricalRecord.category.in_(sorted(categories)))
        .order_by(HistoricalRecord.confidence.desc(), HistoricalRecord.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def list_movement_event_alerts(
    db: Session, source_id: str, event_id: str, *, limit: int = 25
) -> list[AnalystAlert]:
    statement: Select[tuple[AnalystAlert]] = (
        select(AnalystAlert)
        .where(
            AnalystAlert.source_id == source_id,
            AnalystAlert.evidence_resource_type == "movement_event",
            AnalystAlert.evidence_resource_id == event_id,
        )
        .order_by(AnalystAlert.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def observations_are_time_ordered(
    start_observation: VisualObservation, end_observation: VisualObservation
) -> bool:
    return end_observation.timestamp_seconds >= start_observation.timestamp_seconds


def calculate_pixel_distance(start: VisualObservation, end: VisualObservation) -> float:
    start_x, start_y = _center(start)
    end_x, end_y = _center(end)
    return hypot(end_x - start_x, end_y - start_y)


def _event_options() -> tuple[Any, ...]:
    return (
        selectinload(MovementEvent.start_observation),
        selectinload(MovementEvent.end_observation),
    )


def _center(observation: VisualObservation) -> tuple[float, float]:
    return (
        observation.bbox_x + observation.bbox_width / 2,
        observation.bbox_y + observation.bbox_height / 2,
    )


def _bbox_delta(start: VisualObservation, end: VisualObservation) -> dict[str, float]:
    return {
        "x": end.bbox_x - start.bbox_x,
        "y": end.bbox_y - start.bbox_y,
        "width": end.bbox_width - start.bbox_width,
        "height": end.bbox_height - start.bbox_height,
    }


def _movement_summary(
    start_observation: VisualObservation,
    end_observation: VisualObservation,
    pixel_distance: float,
) -> str:
    return (
        "Movement candidate for human analyst review: temporal evidence changed "
        f"from {start_observation.timestamp_seconds:.2f}s to "
        f"{end_observation.timestamp_seconds:.2f}s with "
        f"{pixel_distance:.2f}px center distance. "
        "This does not infer hostile intent or recommend operational action."
    )


def _quality_note(
    start_observation: VisualObservation,
    end_observation: VisualObservation,
    quality_score: float,
) -> str:
    return (
        "Movement candidate quality for human analyst review: score "
        f"{quality_score:.2f} based on the lower of the source observation confidences; "
        f"verification statuses were {start_observation.verification_status} and "
        f"{end_observation.verification_status}. This is evidence triage only and does "
        "not infer hostile intent or recommend operational action."
    )


def _get_existing_movement_event(
    db: Session,
    source_id: str,
    start_observation_id: str,
    end_observation_id: str,
) -> MovementEvent | None:
    statement: Select[tuple[MovementEvent]] = (
        select(MovementEvent)
        .where(
            MovementEvent.source_id == source_id,
            MovementEvent.start_observation_id == start_observation_id,
            MovementEvent.end_observation_id == end_observation_id,
        )
        .options(*_event_options())
    )
    return db.scalars(statement).first()


def _get_or_create_tracked_object(
    db: Session,
    source_id: str,
    start_observation: VisualObservation,
    end_observation: VisualObservation,
) -> TrackedObject:
    statement: Select[tuple[TrackedObject]] = select(TrackedObject).where(
        TrackedObject.source_id == source_id,
        TrackedObject.category == end_observation.category,
        TrackedObject.label == end_observation.label,
    )
    tracked_object = db.scalars(statement).first()
    if tracked_object is None:
        tracked_object = TrackedObject(
            source_id=source_id,
            category=end_observation.category,
            label=end_observation.label,
            first_observation_id=start_observation.id,
            latest_observation_id=end_observation.id,
            observation_count=2,
            verification_status="unverified",
        )
        db.add(tracked_object)
        db.flush()
    else:
        tracked_object.latest_observation_id = end_observation.id
        tracked_object.observation_count = max(tracked_object.observation_count, 2)
    return tracked_object
