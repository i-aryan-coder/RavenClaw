from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import (
    AgentAnalysisDraftListResponse,
    AgentAnalysisDraftRead,
    AgentDraftGenerate,
    AgentDraftReviewUpdate,
)
from app.services.intelligence_agent import (
    draft_to_schema,
    generate_agent_draft,
    get_agent_draft,
    list_agent_drafts,
    update_agent_draft_review,
)
from app.services.job_repository import (
    create_processing_job,
    mark_job_completed,
    mark_job_error,
)
from app.services.report_repository import get_intelligence_report
from app.services.video_repository import get_video_source

router = APIRouter(prefix="/agent", tags=["agent"])
DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post("/drafts", response_model=AgentAnalysisDraftRead, status_code=status.HTTP_201_CREATED)
def post_agent_draft(payload: AgentDraftGenerate, db: DbSession) -> AgentAnalysisDraftRead:
    if get_video_source(db, payload.source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    if payload.base_report_id:
        report = get_intelligence_report(db, payload.base_report_id)
        if report is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Base report not found."
            )
        if report.source_id != payload.source_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Base report must belong to the selected source.",
            )
    job = create_processing_job(
        db,
        job_type="agent_draft_generation",
        source_id=payload.source_id,
        resource_type="agent_analysis_draft",
        message="AI draft generation started.",
        metadata={"base_report_id": payload.base_report_id},
    )
    try:
        draft = generate_agent_draft(db, payload)
    except RuntimeError as exc:
        mark_job_error(db, job.id, str(exc))
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        mark_job_error(db, job.id, str(exc))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    mark_job_completed(
        db,
        job.id,
        resource_id=draft.id,
        progress_current=1,
        progress_total=1,
        message="AI draft generation completed.",
    )
    return draft_to_schema(draft)


@router.get("/drafts", response_model=AgentAnalysisDraftListResponse)
def get_agent_drafts(
    db: DbSession,
    source_id: str | None = None,
    limit: Limit = 50,
) -> AgentAnalysisDraftListResponse:
    drafts = list_agent_drafts(db, source_id, limit)
    return AgentAnalysisDraftListResponse(items=[draft_to_schema(draft) for draft in drafts])


@router.get("/drafts/{draft_id}", response_model=AgentAnalysisDraftRead)
def get_agent_draft_by_id(draft_id: str, db: DbSession) -> AgentAnalysisDraftRead:
    draft = get_agent_draft(db, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent draft not found.")
    return draft_to_schema(draft)


@router.patch("/drafts/{draft_id}/review", response_model=AgentAnalysisDraftRead)
def patch_agent_draft_review(
    draft_id: str, payload: AgentDraftReviewUpdate, db: DbSession
) -> AgentAnalysisDraftRead:
    draft = get_agent_draft(db, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent draft not found.")
    return draft_to_schema(update_agent_draft_review(db, draft, payload))
