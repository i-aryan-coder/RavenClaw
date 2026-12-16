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



