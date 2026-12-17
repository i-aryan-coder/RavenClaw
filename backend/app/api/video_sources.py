from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas import (
    SourceActionResponse,
    VideoFrameListResponse,
    VideoFrameRead,
    VideoSourceCreate,
    VideoSourceListResponse,
    VideoSourceRead,
)
from app.services.frame_extractor import extract_frames_for_source, request_stop, resolve_video_path
from app.services.job_repository import create_processing_job, job_to_schema
from app.services.video_repository import (
    create_video_source,
    get_latest_video_frame,
    get_source_video_frame,
    get_video_source,
    list_video_frames,
    list_video_source_schemas,
    source_to_schema,
)

router = APIRouter(prefix="/video-sources", tags=["video sources"])
DbSession = Annotated[Session, Depends(get_db)]
FrameLimit = Annotated[int, Query(ge=1, le=1000)]


@router.post("", response_model=VideoSourceRead, status_code=status.HTTP_201_CREATED)
def create_source(payload: VideoSourceCreate, db: DbSession) -> VideoSourceRead:
    if payload.source_type == "file" and not resolve_video_path(payload.uri).exists():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local video file does not exist under the configured data root.",
        )
    return source_to_schema(create_video_source(db, payload, settings.default_frame_sample_rate))


@router.get("", response_model=VideoSourceListResponse)
def list_sources(db: DbSession) -> VideoSourceListResponse:
    return VideoSourceListResponse(items=list_video_source_schemas(db))


@router.get("/{source_id}", response_model=VideoSourceRead)
def get_source(source_id: str, db: DbSession) -> VideoSourceRead:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    return source_to_schema(source, get_latest_video_frame(db, source.id))


@router.get("/{source_id}/frames", response_model=VideoFrameListResponse)
def get_source_frames(
    source_id: str,
    db: DbSession,
    limit: FrameLimit = 100,
) -> VideoFrameListResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    return VideoFrameListResponse(items=list_video_frames(db, source_id, limit))


@router.get("/{source_id}/frames/latest", response_model=VideoFrameRead)
def get_latest_source_frame(source_id: str, db: DbSession) -> VideoFrameRead:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    frame = get_latest_video_frame(db, source_id)
    if frame is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video frame not found.")
    return frame


@router.get("/{source_id}/frames/{frame_id}/image", response_class=FileResponse)
def get_source_frame_image(source_id: str, frame_id: str, db: DbSession) -> FileResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    frame = get_source_video_frame(db, source_id, frame_id)
    if frame is None or frame.storage_uri is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video frame not found.")
    frame_path = Path(frame.storage_uri)
    if not frame_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Video frame image is unavailable."
        )
    return FileResponse(frame_path, media_type="image/jpeg", filename=frame_path.name)


@router.post("/{source_id}/start", response_model=SourceActionResponse)
def start_source(
    source_id: str,
    background_tasks: BackgroundTasks,
    db: DbSession,
) -> SourceActionResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    if source.status == "running":
        return SourceActionResponse(
            source=source_to_schema(source, get_latest_video_frame(db, source.id)),
            message="Source is already running.",
        )

    source.status = "registered"
    source.last_error = None
    db.commit()
    db.refresh(source)
    job = create_processing_job(
        db,
        job_type="frame_extraction",
        source_id=source.id,
        resource_type="video_source",
        resource_id=source.id,
        message="Frame extraction queued.",
        metadata={"source_name": source.name},
    )
    background_tasks.add_task(extract_frames_for_source, source_id, job.id)
    return SourceActionResponse(
        source=source_to_schema(source, get_latest_video_frame(db, source.id)),
        message="Frame extraction started.",
        job=job_to_schema(job),
    )


@router.post("/{source_id}/stop", response_model=SourceActionResponse)
def stop_source(source_id: str, db: DbSession) -> SourceActionResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    source = request_stop(db, source)
    message = "Stop requested." if source.status == "stopped" else "Source was not running."
    return SourceActionResponse(
        source=source_to_schema(source, get_latest_video_frame(db, source.id)), message=message
    )

