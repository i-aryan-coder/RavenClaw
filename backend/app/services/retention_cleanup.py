from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import VideoFrame, VideoSource
from app.schemas import RetentionCleanupResponse, RetentionCleanupSourceResult
from app.services.audit_repository import record_audit_event
from app.services.job_repository import (
    create_processing_job,
    job_to_schema,
    mark_job_completed,
    mark_job_error,
    mark_job_running,
    update_job_progress,
)

RETENTION_JOB_TYPE = "frame_retention_cleanup"
RETENTION_SAFETY_BOUNDARY = (
    "Retention cleanup removes expired local video frames for privacy and storage control only; "
    "it supports evidence review and does not alter analyst conclusions or provide "
    "operational guidance."
)


class RetentionCleanupInputError(ValueError):
    pass


@dataclass(frozen=True)
class FrameRetentionPruneResult:
    pruned_frame_count: int
    deleted_file_count: int
    missing_file_count: int


def run_retention_cleanup(
    db: Session,
    *,
    retention_hours: int | None = None,
    source_ids: list[str] | None = None,
    actor: str = "system-retention-cleanup",
) -> RetentionCleanupResponse:
    resolved_retention_hours = retention_hours or settings.rtsp_frame_retention_hours
    if resolved_retention_hours <= 0:
        raise RetentionCleanupInputError("retention_hours must be greater than 0")

    sources = _list_cleanup_sources(db, source_ids)
    cutoff = datetime.now(UTC) - timedelta(hours=resolved_retention_hours)
    job = create_processing_job(
        db,
        job_type=RETENTION_JOB_TYPE,
        resource_type="video_frame",
        progress_total=len(sources),
        message="Retention cleanup queued.",
        metadata={
            "retention_hours": resolved_retention_hours,
            "source_count": len(sources),
            "cutoff_iso": cutoff.isoformat(),
        },
    )
    mark_job_running(db, job.id, message="Retention cleanup running.")

    try:
        items: list[RetentionCleanupSourceResult] = []
        total_pruned_frames = 0
        total_deleted_files = 0
        total_missing_files = 0
        for index, source in enumerate(sources, start=1):
            result = prune_source_frames_older_than(db, source, cutoff)
            total_pruned_frames += result.pruned_frame_count
            total_deleted_files += result.deleted_file_count
            total_missing_files += result.missing_file_count
            items.append(
                RetentionCleanupSourceResult(
                    source_id=source.id,
                    source_name=source.name,
                    pruned_frame_count=result.pruned_frame_count,
                    deleted_file_count=result.deleted_file_count,
                    missing_file_count=result.missing_file_count,
                )
            )
            update_job_progress(
                db,
                job.id,
                progress_current=index,
                message=f"Retention cleanup processed {index} of {len(sources)} sources.",
            )

        completed_job = mark_job_completed(
            db,
            job.id,
            progress_current=len(sources),
            progress_total=len(sources),
            message=f"Retention cleanup removed {total_pruned_frames} expired frames.",
        )
        record_audit_event(
            db,
            actor=actor,
            action="retention_cleanup_completed",
            resource_type="video_frame",
            resource_id=completed_job.id if completed_job else job.id,
            details={
                "retention_hours": resolved_retention_hours,
                "source_count": len(sources),
                "total_pruned_frames": total_pruned_frames,
                "total_deleted_files": total_deleted_files,
                "total_missing_files": total_missing_files,
                "cutoff_iso": cutoff.isoformat(),
            },
        )
        latest_job = completed_job or job
        return RetentionCleanupResponse(
            retention_hours=resolved_retention_hours,
            cutoff_at=cutoff,
            source_count=len(sources),
            total_pruned_frames=total_pruned_frames,
            total_deleted_files=total_deleted_files,
            total_missing_files=total_missing_files,
            items=items,
            job=job_to_schema(latest_job),
            safety_boundary=RETENTION_SAFETY_BOUNDARY,
        )
    except Exception as exc:
        mark_job_error(db, job.id, str(exc), message="Retention cleanup failed.")
        raise


def prune_source_frames_older_than(
    db: Session, source: VideoSource, cutoff: datetime
) -> FrameRetentionPruneResult:
    frames = list(
        db.scalars(
            select(VideoFrame)
            .where(VideoFrame.source_id == source.id)
            .order_by(VideoFrame.created_at.asc())
        ).all()
    )
    pruned_frame_count = 0
    deleted_file_count = 0
    missing_file_count = 0
    for frame in frames:
        created_at = _normalize_datetime(frame.created_at, cutoff)
        if created_at >= cutoff:
            continue
        if frame.storage_uri:
            frame_path = Path(frame.storage_uri)
            if frame_path.exists():
                frame_path.unlink()
                deleted_file_count += 1
            else:
                missing_file_count += 1
        db.delete(frame)
        pruned_frame_count += 1

    if pruned_frame_count:
        source.extracted_frame_count = max(0, source.extracted_frame_count - pruned_frame_count)
        db.commit()
        db.refresh(source)
    return FrameRetentionPruneResult(
        pruned_frame_count=pruned_frame_count,
        deleted_file_count=deleted_file_count,
        missing_file_count=missing_file_count,
    )


def _list_cleanup_sources(db: Session, source_ids: list[str] | None) -> list[VideoSource]:
    statement: Select[tuple[VideoSource]] = select(VideoSource).order_by(VideoSource.name.asc())
    if source_ids:
        unique_source_ids = list(dict.fromkeys(source_ids))
        statement = statement.where(VideoSource.id.in_(unique_source_ids))
        sources = list(db.scalars(statement).all())
        found_source_ids = {source.id for source in sources}
        missing_source_ids = [
            source_id for source_id in unique_source_ids if source_id not in found_source_ids
        ]
        if missing_source_ids:
            raise RetentionCleanupInputError(
                f"Unknown video source IDs for retention cleanup: {', '.join(missing_source_ids)}"
            )
        return sources
    return list(db.scalars(statement).all())


def _normalize_datetime(value: datetime, reference: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=reference.tzinfo)
    return value
