from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import (
    DetectionEvaluationReport,
    DetectionRunActionResponse,
    DetectionRunCreate,
    DetectionRunListResponse,
    DetectorName,
    ObservationCategorySummary,
    ObservationSummaryResponse,
    VisualObservationListResponse,
)
from app.services.baseline_detector import DETECTOR_NAME as BASELINE_DETECTOR_NAME
from app.services.baseline_detector import run_baseline_detection
from app.services.detection_repository import (
    build_detection_evaluation_report,
    create_detection_run,
    get_detection_run,
    get_latest_detection_run_for_evaluation,
    list_detection_runs,
    list_observations,
    summarize_observations,
)
from app.services.job_repository import create_processing_job, job_to_schema
from app.services.video_repository import get_video_source
from app.services.yolo_detector import DETECTOR_NAME as YOLO_DETECTOR_NAME
from app.services.yolo_detector import run_yolo_detection

router = APIRouter(prefix="/video-sources/{source_id}/detections", tags=["detections"])
DbSession = Annotated[Session, Depends(get_db)]
ObservationLimit = Annotated[int, Query(ge=1, le=1000)]


@router.post(
    "/runs",
    response_model=DetectionRunActionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_detection_run(
    source_id: str,
    payload: DetectionRunCreate,
    background_tasks: BackgroundTasks,
    db: DbSession,
) -> DetectionRunActionResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    if source.extracted_frame_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Extract frames before starting detection.",
        )
    run = create_detection_run(
        db,
        source_id,
        payload.detector_name,
        payload.confidence_threshold,
        payload.frame_limit,
    )
    job = create_processing_job(
        db,
        job_type="detection",
        source_id=source.id,
        resource_type="detection_run",
        resource_id=run.id,
        message="Detection queued.",
        metadata={
            "detector_name": payload.detector_name,
            "confidence_threshold": payload.confidence_threshold,
        },
    )
    if payload.detector_name == BASELINE_DETECTOR_NAME:
        background_tasks.add_task(
            run_baseline_detection,
            run.id,
            payload.frame_limit,
            payload.confidence_threshold,
            job.id,
        )
    elif payload.detector_name == YOLO_DETECTOR_NAME:
        background_tasks.add_task(
            run_yolo_detection,
            run.id,
            payload.frame_limit,
            payload.confidence_threshold,
            job.id,
        )
    return DetectionRunActionResponse(
        run=run,
        message="Detection run started.",
        job=job_to_schema(job),
    )


@router.get("/runs", response_model=DetectionRunListResponse)
def get_detection_runs(source_id: str, db: DbSession) -> DetectionRunListResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    return DetectionRunListResponse(items=list_detection_runs(db, source_id))


@router.get("/observations", response_model=VisualObservationListResponse)
def get_observations(
    source_id: str,
    db: DbSession,
    limit: ObservationLimit = 200,
    run_id: str | None = None,
) -> VisualObservationListResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    return VisualObservationListResponse(items=list_observations(db, source_id, run_id, limit))


@router.get("/summary", response_model=ObservationSummaryResponse)
def get_observation_summary(source_id: str, db: DbSession) -> ObservationSummaryResponse:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")

    categories = [
        ObservationCategorySummary(
            category=category,
            count=count,
            max_confidence=max_confidence,
        )
        for category, count, max_confidence in summarize_observations(db, source_id)
    ]
    return ObservationSummaryResponse(
        source_id=source_id,
        total_observations=sum(category.count for category in categories),
        categories=categories,
    )


@router.get("/evaluation-report", response_model=DetectionEvaluationReport)
def get_detection_evaluation_report(
    source_id: str,
    db: DbSession,
    run_id: str | None = None,
    detector_name: DetectorName | None = None,
) -> DetectionEvaluationReport:
    source = get_video_source(db, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")

    if run_id is not None:
        run = get_detection_run(db, run_id)
        if run is None or run.source_id != source_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Detection run not found.")
        if detector_name is not None and run.detector_name != detector_name:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Detection run not found for the requested detector.",
            )
    else:
        run = get_latest_detection_run_for_evaluation(db, source_id, detector_name)

    return build_detection_evaluation_report(db, source_id, run)
