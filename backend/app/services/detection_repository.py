from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import DetectionRun, VideoFrame, VisualObservation
from app.schemas import (
    DetectionEvaluationConfidenceStats,
    DetectionEvaluationDetectorConfig,
    DetectionEvaluationReport,
    DetectionEvaluationVerificationCounts,
    MetricCount,
)

LOW_CONFIDENCE_THRESHOLD = 0.5


def create_detection_run(
    db: Session,
    source_id: str,
    detector_name: str,
    confidence_threshold: float,
    frame_limit: int | None,
) -> DetectionRun:
    run = DetectionRun(
        source_id=source_id,
        detector_name=detector_name,
        requested_confidence_threshold=confidence_threshold,
        requested_frame_limit=frame_limit,
    )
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


def get_latest_detection_run_for_evaluation(
    db: Session, source_id: str, detector_name: str | None = None
) -> DetectionRun | None:
    statement: Select[tuple[DetectionRun]] = (
        select(DetectionRun)
        .where(DetectionRun.source_id == source_id)
        .order_by(DetectionRun.created_at.desc())
    )
    if detector_name is not None:
        statement = statement.where(DetectionRun.detector_name == detector_name)
    return db.scalars(statement).first()


def build_detection_evaluation_report(
    db: Session, source_id: str, run: DetectionRun | None
) -> DetectionEvaluationReport:
    if run is None:
        return _empty_detection_evaluation_report(source_id)

    observations = _list_observations_for_run(db, run.id)
    verification_counts = _verification_counts(observations)
    observation_count = len(observations)
    reviewed_count = (
        verification_counts.needs_review
        + verification_counts.verified
        + verification_counts.rejected
    )
    review_coverage_percent = round(
        reviewed_count / observation_count * 100.0, 2
    ) if observation_count else 0.0
    low_confidence_count = sum(
        1 for observation in observations if observation.confidence < LOW_CONFIDENCE_THRESHOLD
    )

    return DetectionEvaluationReport(
        source_id=source_id,
        selected_run_id=run.id,
        detector_name=run.detector_name,
        detector_version=run.detector_version,
        detector_config=DetectionEvaluationDetectorConfig(
            confidence_threshold=run.requested_confidence_threshold,
            frame_limit=run.requested_frame_limit,
        ),
        run_status=run.status,
        run_last_error=run.last_error,
        total_frames=run.total_frames,
        processed_frames=run.processed_frames,
        observation_count=observation_count,
        category_counts=_category_counts(observations),
        confidence=_confidence_stats(observations),
        verification_counts=verification_counts,
        review_coverage_percent=review_coverage_percent,
        low_confidence_threshold=LOW_CONFIDENCE_THRESHOLD,
        low_confidence_count=low_confidence_count,
        confidence_bands=_confidence_bands(observations),
        recommended_review_steps=_recommended_review_steps(
            run=run,
            observation_count=observation_count,
            verification_counts=verification_counts,
            low_confidence_count=low_confidence_count,
        ),
    )


def _list_observations_for_run(db: Session, run_id: str) -> list[VisualObservation]:
    statement: Select[tuple[VisualObservation]] = (
        select(VisualObservation)
        .where(VisualObservation.run_id == run_id)
        .order_by(VisualObservation.timestamp_seconds.asc(), VisualObservation.confidence.desc())
    )
    return list(db.scalars(statement).all())


def _empty_detection_evaluation_report(source_id: str) -> DetectionEvaluationReport:
    return DetectionEvaluationReport(
        source_id=source_id,
        selected_run_id=None,
        detector_name=None,
        detector_version=None,
        detector_config=DetectionEvaluationDetectorConfig(
            confidence_threshold=None,
            frame_limit=None,
        ),
        run_status=None,
        run_last_error=None,
        total_frames=0,
        processed_frames=0,
        observation_count=0,
        category_counts=[],
        confidence=DetectionEvaluationConfidenceStats(
            min_confidence=None,
            max_confidence=None,
            average_confidence=None,
        ),
        verification_counts=DetectionEvaluationVerificationCounts(
            unverified=0,
            needs_review=0,
            verified=0,
            rejected=0,
        ),
        review_coverage_percent=0.0,
        low_confidence_threshold=LOW_CONFIDENCE_THRESHOLD,
        low_confidence_count=0,
        confidence_bands=[],
        recommended_review_steps=[
            "Run detection on extracted frames before evaluating detector output for analyst review."
        ],
    )


def _verification_counts(
    observations: list[VisualObservation],
) -> DetectionEvaluationVerificationCounts:
    counts = {"unverified": 0, "needs_review": 0, "verified": 0, "rejected": 0}
    for observation in observations:
        if observation.verification_status in counts:
            counts[observation.verification_status] += 1
    return DetectionEvaluationVerificationCounts(**counts)


def _category_counts(observations: list[VisualObservation]) -> list[MetricCount]:
    counts: dict[str, int] = {}
    for observation in observations:
        counts[observation.category] = counts.get(observation.category, 0) + 1
    return [
        MetricCount(name=name, count=count)
        for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def _confidence_stats(observations: list[VisualObservation]) -> DetectionEvaluationConfidenceStats:
    if not observations:
        return DetectionEvaluationConfidenceStats(
            min_confidence=None,
            max_confidence=None,
            average_confidence=None,
        )

    values = [observation.confidence for observation in observations]
    return DetectionEvaluationConfidenceStats(
        min_confidence=round(min(values), 4),
        max_confidence=round(max(values), 4),
        average_confidence=round(sum(values) / len(values), 4),
    )


def _confidence_bands(observations: list[VisualObservation]) -> list[MetricCount]:
    bands = {
        "low_lt_0_50": 0,
        "medium_0_50_to_0_74": 0,
        "high_gte_0_75": 0,
    }
    for observation in observations:
        if observation.confidence < LOW_CONFIDENCE_THRESHOLD:
            bands["low_lt_0_50"] += 1
        elif observation.confidence < 0.75:
            bands["medium_0_50_to_0_74"] += 1
        else:
            bands["high_gte_0_75"] += 1
    return [MetricCount(name=name, count=count) for name, count in bands.items()]


def _recommended_review_steps(
    *,
    run: DetectionRun,
    observation_count: int,
    verification_counts: DetectionEvaluationVerificationCounts,
    low_confidence_count: int,
) -> list[str]:
    steps: list[str] = []
    if run.status == "error":
        steps.append("Review the detection processing job and correct detector configuration before rerunning.")
    if run.status in {"queued", "running"}:
        steps.append("Wait for the detection run to finish before treating evaluation metrics as complete.")
    if run.status == "completed" and observation_count == 0:
        steps.append(
            "Review sampled frames and detector threshold; zero observations are not a ground-truth false-negative measurement."
        )
    if verification_counts.unverified:
        steps.append("Review unverified observations and record analyst verification decisions.")
    if verification_counts.needs_review:
        steps.append("Resolve needs-review observations with evidence-linked analyst notes.")
    if verification_counts.rejected:
        steps.append(
            "Inspect rejected observations as possible false-positive patterns for threshold or category tuning."
        )
    if low_confidence_count:
        steps.append("Prioritize low-confidence observations for human review before using them in reports.")
    if not steps:
        steps.append("Continue periodic analyst quality review as new evidence is collected.")
    return steps
