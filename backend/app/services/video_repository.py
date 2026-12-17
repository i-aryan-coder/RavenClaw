from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import VideoFrame, VideoSource
from app.schemas import SourceHealthStatus, VideoSourceCreate, VideoSourceRead

STALE_FRAME_SECONDS = 120.0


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


def list_stream_video_sources(db: Session, limit: int = 5) -> list[VideoSource]:
    statement: Select[tuple[VideoSource]] = (
        select(VideoSource)
        .where(VideoSource.source_type.in_(["rtsp", "webrtc"]))
        .order_by(VideoSource.created_at.asc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def list_video_sources_by_ids(db: Session, source_ids: list[str]) -> list[VideoSource]:
    if not source_ids:
        return []
    sources = list(db.scalars(select(VideoSource).where(VideoSource.id.in_(source_ids))).all())
    by_id = {source.id: source for source in sources}
    return [by_id[source_id] for source_id in source_ids if source_id in by_id]


def source_to_schema(
    source: VideoSource, latest_frame: VideoFrame | None = None
) -> VideoSourceRead:
    latest_frame_at = latest_frame.created_at if latest_frame else None
    seconds_since_latest_frame = _seconds_since(latest_frame_at)
    return VideoSourceRead(
        id=source.id,
        name=source.name,
        source_type=source.source_type,
        uri=source.uri,
        status=source.status,
        frame_sample_rate=source.frame_sample_rate,
        frame_count=source.frame_count,
        extracted_frame_count=source.extracted_frame_count,
        width=source.width,
        height=source.height,
        fps=source.fps,
        duration_seconds=source.duration_seconds,
        last_error=source.last_error,
        health_status=_derive_source_health(source, seconds_since_latest_frame),
        latest_frame_at=latest_frame_at,
        seconds_since_latest_frame=seconds_since_latest_frame,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def list_video_source_schemas(db: Session) -> list[VideoSourceRead]:
    return [
        source_to_schema(source, get_latest_video_frame(db, source.id))
        for source in list_video_sources(db)
    ]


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


def _seconds_since(value: datetime | None) -> float | None:
    if value is None:
        return None
    comparable = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return max(0.0, (datetime.now(UTC) - comparable).total_seconds())


def _derive_source_health(
    source: VideoSource, seconds_since_latest_frame: float | None
) -> SourceHealthStatus:
    if source.status == "error":
        return "error"
    if source.status == "running":
        if seconds_since_latest_frame is None:
            return "pending"
        if seconds_since_latest_frame > STALE_FRAME_SECONDS:
            return "stale"
        return "healthy"
    if source.status == "completed":
        return "healthy" if seconds_since_latest_frame is not None else "pending"
    if source.status == "stopped":
        return "offline"
    return "pending"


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



