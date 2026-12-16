from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.db.session import SessionLocal
from app.models import DetectionRun, VideoFrame, VisualObservation, utc_now
from app.services.detection_repository import list_source_frames_for_detection
from app.services.job_repository import (
    mark_job_completed,
    mark_job_error,
    mark_job_running,
    update_job_progress,
)

DETECTOR_NAME = "baseline_cv"
DETECTOR_VERSION = "0.1.0"
SAFE_LABELS = {
    "vehicle_like": "Vehicle-like object",
    "person_like": "Person-like object",
    "unknown_object": "Unclassified visual object",
}


@dataclass(frozen=True)
class CandidateDetection:
    category: str
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float


def run_baseline_detection(
    run_id: str,
    frame_limit: int | None = None,
    confidence_threshold: float = 0.35,
    job_id: str | None = None,
) -> None:
    with SessionLocal() as db:
        run = db.get(DetectionRun, run_id)
        if run is None or run.status in {"completed", "error"}:
            mark_job_error(db, job_id, "Detection run is unavailable or already terminal.")
            return

        frames = list_source_frames_for_detection(db, run.source_id, frame_limit)
        if not frames:
            run.status = "error"
            run.last_error = "No extracted frames are available for detection."
            run.completed_at = utc_now()
            db.commit()
            mark_job_error(db, job_id, run.last_error)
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
            message="Baseline detection is running.",
        )

        detection_count = 0
        for frame in frames:
            detections = detect_frame_objects(frame, confidence_threshold)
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
            message="Baseline detection completed.",
        )


def detect_frame_objects(
    frame: VideoFrame,
    confidence_threshold: float = 0.35,
) -> list[CandidateDetection]:
    if frame.storage_uri is None:
        return []

    frame_path = Path(frame.storage_uri)
    if not frame_path.exists():
        return []

    image = cv2.imread(str(frame_path))
    if image is None:
        return []

    return detect_image_objects(image, confidence_threshold)


def detect_image_objects(
    image: np.ndarray,
    confidence_threshold: float = 0.35,
) -> list[CandidateDetection]:
    height, width = image.shape[:2]
    if width <= 0 or height <= 0:
        return []

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    kernel = np.ones((3, 3), dtype=np.uint8)
    edges = cv2.dilate(edges, kernel, iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    min_area = max(16.0, width * height * 0.002)
    max_area = width * height * 0.85
    detections: list[CandidateDetection] = []
    for contour in contours:
        x, y, box_width, box_height = cv2.boundingRect(contour)
        area = float(box_width * box_height)
        if area < min_area or area > max_area or box_width <= 0 or box_height <= 0:
            continue

        area_ratio = area / float(width * height)
        confidence = min(0.95, 0.35 + area_ratio * 6.0)
        if confidence < confidence_threshold:
            continue

        detections.append(
            CandidateDetection(
                category=classify_candidate(box_width, box_height, area_ratio),
                confidence=round(confidence, 4),
                bbox_x=round(x / width, 6),
                bbox_y=round(y / height, 6),
                bbox_width=round(box_width / width, 6),
                bbox_height=round(box_height / height, 6),
            )
        )

    return sorted(detections, key=lambda item: item.confidence, reverse=True)


def classify_candidate(box_width: int, box_height: int, area_ratio: float) -> str:
    aspect_ratio = box_width / box_height if box_height else 0.0
    if area_ratio < 0.025 and 0.25 <= aspect_ratio <= 0.9:
        return "person_like"
    if aspect_ratio >= 1.25 or area_ratio >= 0.06:
        return "vehicle_like"
    return "unknown_object"
