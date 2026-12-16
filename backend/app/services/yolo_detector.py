from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import DetectionRun, VisualObservation, utc_now
from app.services.baseline_detector import SAFE_LABELS, CandidateDetection
from app.services.detection_repository import list_source_frames_for_detection
from app.services.job_repository import (
    mark_job_completed,
    mark_job_error,
    mark_job_running,
    update_job_progress,
)

DETECTOR_NAME = "yolo"
DETECTOR_VERSION = "ultralytics-yolo"

AMAD_SAFE_CATEGORY_MAP = {
    "military_tank": "vehicle_like",
    "military_truck": "vehicle_like",
    "military_vehicle": "vehicle_like",
    "civilian_vehicle": "vehicle_like",
    "civilian": "person_like",
    "soldier": "person_like",
}


def run_yolo_detection(
    run_id: str,
    frame_limit: int | None = None,
    confidence_threshold: float | None = None,
    job_id: str | None = None,
) -> None:
    with SessionLocal() as db:
        run = db.get(DetectionRun, run_id)
        if run is None or run.status in {"completed", "error"}:
            mark_job_error(db, job_id, "Detection run is unavailable or already terminal.")
            return

        model_path = settings.yolo_model_path
        if not model_path:
            mark_run_error(db, run, "YOLO detector requires YOLO_MODEL_PATH to be configured.")
            mark_job_error(db, job_id, run.last_error or "YOLO detector is not configured.")
            return

        resolved_model_path = Path(model_path)
        if not resolved_model_path.exists():
            mark_run_error(db, run, f"Configured YOLO model was not found: {resolved_model_path}")
            mark_job_error(db, job_id, run.last_error or "YOLO model was not found.")
            return

        try:
            from ultralytics import YOLO
        except ImportError:
            mark_run_error(
                db,
                run,
                "YOLO detector requires the optional 'ultralytics' package to be installed.",
            )
            mark_job_error(db, job_id, run.last_error or "YOLO dependency missing.")
            return

        frames = list_source_frames_for_detection(db, run.source_id, frame_limit)
        if not frames:
            mark_run_error(db, run, "No extracted frames are available for YOLO detection.")
            mark_job_error(db, job_id, run.last_error or "No frames are available.")
            return

        run.status = "running"
        run.detector_version = DETECTOR_VERSION
        run.total_frames = len(frames)
        run.started_at = utc_now()
        run.last_error = None
        db.commit()
        mark_job_running(
            db,
            job_id,
            progress_total=len(frames),
            message="YOLO detection is running.",
        )

        threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else settings.yolo_default_confidence_threshold
        )
        try:
            model = YOLO(str(resolved_model_path))
        except Exception as exc:
            mark_run_error(db, run, f"Failed to load YOLO model: {exc}")
            mark_job_error(db, job_id, run.last_error or str(exc))
            return
        detection_count = 0
        for frame in frames:
            frame_path = Path(frame.storage_uri or "")
            if not frame_path.exists():
                run.processed_frames += 1
                db.commit()
                update_job_progress(
                    db,
                    job_id,
                    progress_current=run.processed_frames,
                    progress_total=len(frames),
                    message=f"Processed {run.processed_frames} frame(s).",
                )
                continue

            try:
                detections = detect_frame_with_model(model, frame_path, threshold)
            except Exception as exc:
                mark_run_error(db, run, f"YOLO inference failed for {frame_path}: {exc}")
                mark_job_error(db, job_id, run.last_error or str(exc))
                return

            for detection in detections:
                db.add(
                    VisualObservation(
                        run_id=run.id,
                        source_id=run.source_id,
                        frame_id=frame.id,
                        frame_index=frame.frame_index,
                        timestamp_seconds=frame.timestamp_seconds,
                        category=detection.category,
                        label=SAFE_LABELS[detection.category],
                        confidence=detection.confidence,
                        bbox_x=detection.bbox_x,
                        bbox_y=detection.bbox_y,
                        bbox_width=detection.bbox_width,
                        bbox_height=detection.bbox_height,
                        evidence_uri=frame.storage_uri,
                    )
                )
                detection_count += 1

            run.processed_frames += 1
            run.detection_count = detection_count
            db.commit()
            update_job_progress(
                db,
                job_id,
                progress_current=run.processed_frames,
                progress_total=len(frames),
                message=f"Processed {run.processed_frames} frame(s).",
            )

        run.status = "completed"
        run.completed_at = utc_now()
        db.commit()
        mark_job_completed(
            db,
            job_id,
            resource_id=run.id,
            progress_current=run.processed_frames,
            progress_total=len(frames),
            message="YOLO detection completed.",
        )


def detect_frame_with_model(
    model: Any,
    frame_path: Path,
    confidence_threshold: float,
) -> list[CandidateDetection]:
    results = model(str(frame_path), conf=confidence_threshold, verbose=False)
    detections: list[CandidateDetection] = []
    for result in results:
        names = normalize_names(getattr(result, "names", {}))
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            continue
        for box in boxes:
            detection = detection_from_yolo_box(box, names)
            if detection is not None and detection.confidence >= confidence_threshold:
                detections.append(detection)
    return detections


def detection_from_yolo_box(box: Any, names: dict[int, str]) -> CandidateDetection | None:
    confidence = float(box.conf[0])
    class_id = int(box.cls[0])
    class_name = names.get(class_id, "unknown")
    category = AMAD_SAFE_CATEGORY_MAP.get(class_name, "unknown_object")
    x_center, y_center, width, height = (float(value) for value in box.xywhn[0])
    if width <= 0.0 or height <= 0.0:
        return None
    return CandidateDetection(
        category=category,
        confidence=round(confidence, 4),
        bbox_x=round(max(0.0, x_center - width / 2), 6),
        bbox_y=round(max(0.0, y_center - height / 2), 6),
        bbox_width=round(min(1.0, width), 6),
        bbox_height=round(min(1.0, height), 6),
    )


def normalize_names(names: Any) -> dict[int, str]:
    if isinstance(names, dict):
        return {int(key): str(value) for key, value in names.items()}
    if isinstance(names, list):
        return {index: str(value) for index, value in enumerate(names)}
    return {}


def mark_run_error(db: Any, run: DetectionRun, message: str) -> None:
    run.status = "error"
    run.last_error = message
    run.completed_at = utc_now()
    db.commit()
