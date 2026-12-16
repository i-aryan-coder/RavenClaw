from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import (
    IntelligenceReportGenerate,
    IntelligenceReportListResponse,
    IntelligenceReportRead,
)
from app.services.job_repository import (
    create_processing_job,
    mark_job_completed,
    mark_job_error,
)
from app.services.report_repository import (
    generate_intelligence_report,
    get_intelligence_report,
    list_intelligence_reports,
    report_to_schema,
)
from app.services.video_repository import get_video_source

router = APIRouter(prefix="/reports", tags=["reports"])
DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "/generate",
    response_model=IntelligenceReportRead,
    status_code=status.HTTP_201_CREATED,
)
def post_report_generation(
    payload: IntelligenceReportGenerate, db: DbSession
) -> IntelligenceReportRead:
    source = get_video_source(db, payload.source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    job = create_processing_job(
        db,
        job_type="report_generation",
        source_id=source.id,
        resource_type="intelligence_report",
        message="Report generation started.",
        metadata={"include_unverified": payload.include_unverified},
    )
    try:
        report = generate_intelligence_report(db, payload)
    except Exception as exc:
        mark_job_error(db, job.id, str(exc))
        raise
    mark_job_completed(
        db,
        job.id,
        resource_id=report.id,
        progress_current=1,
        progress_total=1,
        message="Report generation completed.",
    )
    return report_to_schema(report)


@router.get("", response_model=IntelligenceReportListResponse)
def get_reports(
    db: DbSession,
    source_id: str | None = None,
    limit: Limit = 50,
) -> IntelligenceReportListResponse:
    reports = list_intelligence_reports(db, source_id, limit)
    return IntelligenceReportListResponse(items=[report_to_schema(report) for report in reports])


@router.get("/{report_id}", response_model=IntelligenceReportRead)
def get_report(report_id: str, db: DbSession) -> IntelligenceReportRead:
    report = get_intelligence_report(db, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    return report_to_schema(report)
