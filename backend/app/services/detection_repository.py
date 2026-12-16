from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import DetectionRun, VideoFrame, VisualObservation


def create_detection_run(db: Session, source_id: str, detector_name: str) -> DetectionRun:
    run = DetectionRun(source_id=source_id, detector_name=detector_name)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def get_detection_run(db: Session, run_id: str) -> DetectionRun | None:
    return db.get(DetectionRun, run_id)


def list_detection_runs(db: Session, source_id: str) -> list[DetectionRun]:
    statement: Select[tuple[DetectionRun]] = (
        select(DetectionRun)
        .where(DetectionRun.source_id == source_id)
        .order_by(DetectionRun.created_at.desc())
    )
    return list(db.scalars(statement).all())


def list_source_frames_for_detection(
    db: Session, source_id: str, frame_limit: int | None = None
) -> list[VideoFrame]:
    statement: Select[tuple[VideoFrame]] = (
        select(VideoFrame)
        .where(VideoFrame.source_id == source_id)
        .order_by(VideoFrame.frame_index.asc())
    )
    if frame_limit is not None:
        statement = statement.limit(frame_limit)
    return list(db.scalars(statement).all())


def list_observations(
    db: Session, source_id: str, run_id: str | None = None, limit: int = 200
) -> list[VisualObservation]:
    statement: Select[tuple[VisualObservation]] = (
        select(VisualObservation)
        .where(VisualObservation.source_id == source_id)
        .order_by(VisualObservation.timestamp_seconds.asc(), VisualObservation.confidence.desc())
        .limit(limit)
    )
    if run_id is not None:
        statement = statement.where(VisualObservation.run_id == run_id)
    return list(db.scalars(statement).all())


def summarize_observations(db: Session, source_id: str) -> list[tuple[str, int, float]]:
    statement = (
        select(
            VisualObservation.category,
            func.count(VisualObservation.id),
            func.max(VisualObservation.confidence),
        )
        .where(VisualObservation.source_id == source_id)
        .group_by(VisualObservation.category)
        .order_by(func.count(VisualObservation.id).desc())
    )
    return [
        (str(category), int(count), float(max_confidence))
        for category, count, max_confidence in db.execute(statement)
    ]
