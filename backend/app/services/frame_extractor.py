import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Protocol

import cv2
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import VideoFrame, VideoSource, utc_now
from app.services.job_repository import (
    mark_job_completed,
    mark_job_error,
    mark_job_running,
    update_job_progress,
)
from app.services.video_repository import prune_video_frames_older_than

TERMINAL_STATUSES = {"completed", "error", "stopped"}


@dataclass(frozen=True)
class RtspFrameSample:
    payload: bytes
    width: int
    height: int
    timestamp_seconds: float | None = None


class RtspCapture(Protocol):
    def read(self) -> RtspFrameSample:
        pass

    def close(self) -> None:
        pass


class OpenCvRtspCapture:
    def __init__(self, uri: str) -> None:
        self._capture = cv2.VideoCapture(uri)
        if not self._capture.isOpened():
            raise OSError("RTSP source could not be opened.")

    def read(self) -> RtspFrameSample:
        ok, frame = self._capture.read()
        if not ok:
            raise OSError("RTSP frame read failed.")
        encoded_ok, encoded = cv2.imencode(".jpg", frame)
        if not encoded_ok:
            raise OSError("RTSP frame encoding failed.")
        height, width = frame.shape[:2]
        return RtspFrameSample(payload=encoded.tobytes(), width=width, height=height)

    def close(self) -> None:
        self._capture.release()


RtspCaptureFactory = Callable[[VideoSource], RtspCapture]


def create_rtsp_capture(source: VideoSource) -> RtspCapture:
    return OpenCvRtspCapture(source.uri)


rtsp_capture_factory: RtspCaptureFactory = create_rtsp_capture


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

        if source.source_type == "file":
            _extract_file_frames(db, source, job_id)
            return

        if source.source_type == "rtsp":
            _extract_rtsp_frames(db, source, job_id)
            return

        _mark_source_error(
            db, source, job_id, f"Unsupported video source type: {source.source_type}."
        )


def _extract_file_frames(db: Session, source: VideoSource, job_id: str | None = None) -> None:
    video_path = resolve_video_path(source.uri)
    if not video_path.exists():
        _mark_source_error(db, source, job_id, f"Video file not found: {video_path}")
        return

    output_dir = Path(settings.frame_output_root) / source.id
    output_dir.mkdir(parents=True, exist_ok=True)

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        _mark_source_error(db, source, job_id, f"Unable to open video file: {video_path}")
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
        _mark_source_error(db, source, job_id, str(exc))
    finally:
        capture.release()


def _extract_rtsp_frames(db: Session, source: VideoSource, job_id: str | None = None) -> None:
    output_dir = Path(settings.frame_output_root) / source.id
    output_dir.mkdir(parents=True, exist_ok=True)

    source.status = "running"
    source.last_error = None
    db.commit()
    mark_job_running(db, job_id, message="RTSP frame sampling is running.")

    capture: RtspCapture | None = None
    frame_index = source.extracted_frame_count
    captured_this_run = 0
    failures = 0

    try:
        while captured_this_run < settings.rtsp_max_frames_per_run:
            db.refresh(source)
            if source.status == "stopped":
                break

            if capture is None:
                try:
                    capture = rtsp_capture_factory(source)
                    failures = 0
                except OSError as exc:
                    failures += 1
                    if failures >= settings.rtsp_reconnect_attempts:
                        raise OSError(
                            f"Unable to open RTSP source after {failures} attempt(s): {exc}"
                        ) from exc
                    time.sleep(settings.rtsp_reconnect_delay_seconds)
                    continue

            try:
                sample = capture.read()
            except OSError as exc:
                capture.close()
                capture = None
                failures += 1
                if failures >= settings.rtsp_reconnect_attempts:
                    raise OSError(
                        f"RTSP sampling failed after {failures} attempt(s): {exc}"
                    ) from exc
                time.sleep(settings.rtsp_reconnect_delay_seconds)
                continue

            failures = 0
            frame_path = output_dir / f"frame_{frame_index:08d}.jpg"
            frame_path.write_bytes(sample.payload)
            timestamp_seconds = sample.timestamp_seconds
            if timestamp_seconds is None:
                timestamp_seconds = frame_index / source.frame_sample_rate
            db.add(
                VideoFrame(
                    source_id=source.id,
                    frame_index=frame_index,
                    timestamp_seconds=timestamp_seconds,
                    storage_uri=str(frame_path),
                    width=sample.width,
                    height=sample.height,
                )
            )
            source.extracted_frame_count = frame_index + 1
            source.frame_count = max(source.frame_count, source.extracted_frame_count)
            source.width = sample.width
            source.height = sample.height
            db.commit()
            prune_video_frames_older_than(
                db,
                source.id,
                utc_now() - timedelta(hours=settings.rtsp_frame_retention_hours),
            )
            update_job_progress(
                db,
                job_id,
                progress_current=captured_this_run + 1,
                progress_total=settings.rtsp_max_frames_per_run,
                message=f"Sampled {source.extracted_frame_count} RTSP frame(s).",
            )
            frame_index += 1
            captured_this_run += 1
            time.sleep(1 / source.frame_sample_rate)

        db.refresh(source)
        if source.status != "stopped":
            source.status = "completed"
        db.commit()
        final_status = "RTSP sampling stopped." if source.status == "stopped" else None
        mark_job_completed(
            db,
            job_id,
            progress_current=captured_this_run,
            progress_total=settings.rtsp_max_frames_per_run,
            message=final_status or "RTSP sampling completed.",
        )
    except Exception as exc:
        _mark_source_error(db, source, job_id, str(exc))
    finally:
        if capture is not None:
            capture.close()


def _mark_source_error(db: Session, source: VideoSource, job_id: str | None, message: str) -> None:
    source.status = "error"
    source.last_error = message
    db.commit()
    mark_job_error(db, job_id, message)

