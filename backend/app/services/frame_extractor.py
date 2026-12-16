from pathlib import Path

import cv2
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import VideoFrame, VideoSource
from app.services.job_repository import (
    mark_job_completed,
    mark_job_error,
    mark_job_running,
    update_job_progress,
)

TERMINAL_STATUSES = {"completed", "error", "stopped"}


def resolve_video_path(uri: str) -> Path:
    candidate = Path(uri)
    if candidate.is_absolute():
        return candidate
    return Path(settings.data_root) / candidate


def request_stop(db: Session, source: VideoSource) -> VideoSource:
    if source.status == "running":
        source.status = "stopped"
        db.commit()
        db.refresh(source)
    return source


def extract_frames_for_source(source_id: str, job_id: str | None = None) -> None:
    with SessionLocal() as db:
        source = db.get(VideoSource, source_id)
        if source is None or source.status in TERMINAL_STATUSES:
            mark_job_error(db, job_id, "Video source is unavailable or already terminal.")
            return

        if source.source_type != "file":
            source.status = "error"
            source.last_error = "Only local file sources are supported in Phase 1."
            db.commit()
            mark_job_error(db, job_id, source.last_error)
            return

        video_path = resolve_video_path(source.uri)
        if not video_path.exists():
            source.status = "error"
            source.last_error = f"Video file not found: {video_path}"
            db.commit()
            mark_job_error(db, job_id, source.last_error)
            return

        output_dir = Path(settings.frame_output_root) / source.id
        output_dir.mkdir(parents=True, exist_ok=True)

        capture = cv2.VideoCapture(str(video_path))
        if not capture.isOpened():
            source.status = "error"
            source.last_error = f"Unable to open video file: {video_path}"
            db.commit()
            mark_job_error(db, job_id, source.last_error)
            return

        try:
            fps = capture.get(cv2.CAP_PROP_FPS) or 0
            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            sample_every = max(1, round(fps / source.frame_sample_rate)) if fps > 0 else 1

            source.status = "running"
            source.fps = fps or None
            source.width = width or None
            source.height = height or None
            source.frame_count = frame_count
            source.duration_seconds = frame_count / fps if fps > 0 and frame_count > 0 else None
            source.last_error = None
            db.commit()
            mark_job_running(
                db,
                job_id,
                progress_total=frame_count,
                message="Frame extraction is running.",
            )

            frame_index = 0
            extracted = source.extracted_frame_count
            while True:
                db.refresh(source)
                if source.status == "stopped":
                    break

                ok, frame = capture.read()
                if not ok:
                    source.status = "completed"
                    break

                if frame_index % sample_every == 0:
                    timestamp_seconds = frame_index / fps if fps > 0 else float(frame_index)
                    frame_path = output_dir / f"frame_{frame_index:08d}.jpg"
                    cv2.imwrite(str(frame_path), frame)
                    db.add(
                        VideoFrame(
                            source_id=source.id,
                            frame_index=frame_index,
                            timestamp_seconds=timestamp_seconds,
                            storage_uri=str(frame_path),
                            width=width,
                            height=height,
                        )
                    )
                    extracted += 1
                    source.extracted_frame_count = extracted
                    db.commit()
                    update_job_progress(
                        db,
                        job_id,
                        progress_current=frame_index + 1,
                        progress_total=frame_count,
                        message=f"Extracted {extracted} frame(s).",
                    )

                frame_index += 1

            db.commit()
            final_status = "Frame extraction stopped." if source.status == "stopped" else None
            mark_job_completed(
                db,
                job_id,
                progress_current=min(frame_index, frame_count) if frame_count else frame_index,
                progress_total=frame_count,
                message=final_status or "Frame extraction completed.",
            )
        except Exception as exc:
            source.status = "error"
            source.last_error = str(exc)
            db.commit()
            mark_job_error(db, job_id, str(exc))
        finally:
            capture.release()

