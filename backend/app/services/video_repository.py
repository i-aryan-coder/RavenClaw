from datetime import datetime
from pathlib import Path

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import VideoFrame, VideoSource
from app.schemas import VideoSourceCreate


def create_video_source(
    db: Session, payload: VideoSourceCreate, default_frame_sample_rate: float
) -> VideoSource:
    source = VideoSource(
        name=payload.name,
        source_type=payload.source_type,
        uri=payload.uri,
        frame_sample_rate=payload.frame_sample_rate or default_frame_sample_rate,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


def get_video_source(db: Session, source_id: str) -> VideoSource | None:
    return db.get(VideoSource, source_id)


def list_video_sources(db: Session) -> list[VideoSource]:
    return list(db.scalars(select(VideoSource).order_by(VideoSource.created_at.desc())).all())


def list_video_frames(db: Session, source_id: str, limit: int = 100) -> list[VideoFrame]:
    statement: Select[tuple[VideoFrame]] = (
        select(VideoFrame)
        .where(VideoFrame.source_id == source_id)
        .order_by(VideoFrame.frame_index.asc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def get_latest_video_frame(db: Session, source_id: str) -> VideoFrame | None:
    statement: Select[tuple[VideoFrame]] = (
        select(VideoFrame)
        .where(VideoFrame.source_id == source_id)
        .order_by(VideoFrame.frame_index.desc())
        .limit(1)
    )
    return db.scalar(statement)


def get_source_video_frame(db: Session, source_id: str, frame_id: str) -> VideoFrame | None:
    statement: Select[tuple[VideoFrame]] = (
        select(VideoFrame)
        .where(VideoFrame.source_id == source_id, VideoFrame.id == frame_id)
        .limit(1)
    )
    return db.scalar(statement)


def prune_video_frames_older_than(db: Session, source_id: str, cutoff: datetime) -> int:
    frames = list(db.scalars(select(VideoFrame).where(VideoFrame.source_id == source_id)).all())
    pruned = 0
    for frame in frames:
        created_at = frame.created_at
        if created_at.tzinfo is None and cutoff.tzinfo is not None:
            created_at = created_at.replace(tzinfo=cutoff.tzinfo)
        if created_at >= cutoff:
            continue
        if frame.storage_uri:
            frame_path = Path(frame.storage_uri)
            if frame_path.is_file():
                frame_path.unlink()
        db.delete(frame)
        pruned += 1
    if pruned:
        db.commit()
    return pruned



