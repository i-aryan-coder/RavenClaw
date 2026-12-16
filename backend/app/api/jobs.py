from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_api_key
from app.db.session import get_db
from app.schemas import ProcessingJobListResponse, ProcessingJobRead
from app.services.job_repository import get_processing_job, job_to_schema, list_processing_jobs

router = APIRouter(prefix="/jobs", tags=["jobs"], dependencies=[Depends(require_api_key)])
DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=100)]
JobStatus = Literal["queued", "running", "completed", "error"]
StatusFilter = Annotated[JobStatus | None, Query(alias="status")]


@router.get("", response_model=ProcessingJobListResponse)
def get_jobs(
    db: DbSession,
    source_id: str | None = None,
    status_filter: StatusFilter = None,
    limit: Limit = 50,
) -> ProcessingJobListResponse:
    jobs = list_processing_jobs(db, source_id=source_id, status=status_filter, limit=limit)
    return ProcessingJobListResponse(items=[job_to_schema(job) for job in jobs])


@router.get("/{job_id}", response_model=ProcessingJobRead)
def get_job(job_id: str, db: DbSession) -> ProcessingJobRead:
    job = get_processing_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job_to_schema(job)
