import json
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import ProcessingJob, utc_now
from app.schemas import ProcessingJobRead


def create_processing_job(
    db: Session,
    *,
    job_type: str,
    source_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    progress_total: int = 0,
    message: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> ProcessingJob:
    job = ProcessingJob(
        job_type=job_type,
        source_id=source_id,
        resource_type=resource_type,
        resource_id=resource_id,
        progress_total=progress_total,
        message=message,
        metadata_json=json.dumps(_safe_metadata(metadata or {})),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def get_processing_job(db: Session, job_id: str) -> ProcessingJob | None:
    return db.get(ProcessingJob, job_id)


def list_processing_jobs(
    db: Session,
    *,
    source_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[ProcessingJob]:
    statement: Select[tuple[ProcessingJob]] = (
        select(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(limit)
    )
    if source_id is not None:
        statement = statement.where(ProcessingJob.source_id == source_id)
    if status is not None:
        statement = statement.where(ProcessingJob.status == status)
    return list(db.scalars(statement).all())


def mark_job_running(
    db: Session,
    job_id: str | None,
    *,
    progress_total: int | None = None,
    message: str | None = None,
) -> ProcessingJob | None:
    job = _load_job(db, job_id)
    if job is None:
        return None
    job.status = "running"
    job.started_at = job.started_at or utc_now()
    if progress_total is not None:
        job.progress_total = progress_total
    if message is not None:
        job.message = message
    db.commit()
    db.refresh(job)
    return job


def update_job_progress(
    db: Session,
    job_id: str | None,
    *,
    progress_current: int,
    progress_total: int | None = None,
    message: str | None = None,
) -> ProcessingJob | None:
    job = _load_job(db, job_id)
    if job is None:
        return None
    job.progress_current = progress_current
    if progress_total is not None:
        job.progress_total = progress_total
    if message is not None:
        job.message = message
    db.commit()
    db.refresh(job)
    return job


def mark_job_completed(
    db: Session,
    job_id: str | None,
    *,
    resource_id: str | None = None,
    progress_current: int | None = None,
    progress_total: int | None = None,
    message: str | None = None,
) -> ProcessingJob | None:
    job = _load_job(db, job_id)
    if job is None:
        return None
    job.status = "completed"
    job.completed_at = utc_now()
    if resource_id is not None:
        job.resource_id = resource_id
    if progress_total is not None:
        job.progress_total = progress_total
    if progress_current is not None:
        job.progress_current = progress_current
    elif job.progress_total:
        job.progress_current = job.progress_total
    if message is not None:
        job.message = message
    db.commit()
    db.refresh(job)
    return job


def mark_job_error(
    db: Session,
    job_id: str | None,
    error: str,
    *,
    message: str | None = None,
) -> ProcessingJob | None:
    job = _load_job(db, job_id)
    if job is None:
        return None
    job.status = "error"
    job.error = error
    job.message = message or "Job failed."
    job.completed_at = utc_now()
    db.commit()
    db.refresh(job)
    return job


def job_to_schema(job: ProcessingJob) -> ProcessingJobRead:
    return ProcessingJobRead(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        source_id=job.source_id,
        resource_type=job.resource_type,
        resource_id=job.resource_id,
        progress_current=job.progress_current,
        progress_total=job.progress_total,
        message=job.message,
        error=job.error,
        metadata=_safe_metadata(json.loads(job.metadata_json or "{}")),
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


def _load_job(db: Session, job_id: str | None) -> ProcessingJob | None:
    if job_id is None:
        return None
    return db.get(ProcessingJob, job_id)


def _safe_metadata(metadata: dict[str, Any]) -> dict[str, str | int | float | bool | None]:
    safe: dict[str, str | int | float | bool | None] = {}
    for key, value in metadata.items():
        if isinstance(value, str | int | float | bool) or value is None:
            safe[str(key)] = value
        else:
            safe[str(key)] = str(value)
    return safe
