from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import AnalystAnnotation, HistoricalRecord, VisualObservation
from app.schemas import AnalystAnnotationCreate, HistoricalRecordCreate


def get_observation(db: Session, observation_id: str) -> VisualObservation | None:
    return db.get(VisualObservation, observation_id)


def list_recent_observations(db: Session, limit: int = 100) -> list[VisualObservation]:
    statement: Select[tuple[VisualObservation]] = (
        select(VisualObservation)
        .order_by(VisualObservation.created_at.desc(), VisualObservation.confidence.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def update_observation_verification(
    db: Session, observation: VisualObservation, verification_status: str
) -> VisualObservation:
    observation.verification_status = verification_status
    db.commit()
    db.refresh(observation)
    return observation


def create_annotation(
    db: Session, observation_id: str, payload: AnalystAnnotationCreate
) -> AnalystAnnotation:
    annotation = AnalystAnnotation(
        observation_id=observation_id,
        analyst_name=payload.analyst_name,
        note=payload.note,
    )
    db.add(annotation)
    db.commit()
    db.refresh(annotation)
    return annotation


def list_annotations(db: Session, observation_id: str) -> list[AnalystAnnotation]:
    statement: Select[tuple[AnalystAnnotation]] = (
        select(AnalystAnnotation)
        .where(AnalystAnnotation.observation_id == observation_id)
        .order_by(AnalystAnnotation.created_at.desc())
    )
    return list(db.scalars(statement).all())


def create_historical_record(
    db: Session, payload: HistoricalRecordCreate
) -> HistoricalRecord:
    record = HistoricalRecord(**payload.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_historical_records(
    db: Session, category: str | None = None, limit: int = 100
) -> list[HistoricalRecord]:
    statement: Select[tuple[HistoricalRecord]] = (
        select(HistoricalRecord)
        .order_by(HistoricalRecord.created_at.desc())
        .limit(limit)
    )
    if category is not None:
        statement = statement.where(HistoricalRecord.category == category)
    return list(db.scalars(statement).all())


def find_historical_context(
    db: Session, observation: VisualObservation, limit: int = 5
) -> list[HistoricalRecord]:
    statement: Select[tuple[HistoricalRecord]] = (
        select(HistoricalRecord)
        .where(HistoricalRecord.category == observation.category)
        .order_by(HistoricalRecord.confidence.desc(), HistoricalRecord.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())
