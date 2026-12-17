from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_request_actor, require_api_key
from app.db.session import get_db
from app.schemas import (
    EvidencePackageExport,
    OperatorAssistantResponseList,
    OperatorAssistantResponseRead,
    OperatorQueryCreate,
)
from app.services.audit_repository import (
    audit_event_to_schema,
    list_audit_events,
    record_audit_event,
)
from app.services.job_repository import (
    create_processing_job,
    mark_job_completed,
    mark_job_error,
)
from app.services.operator_assistant import (
    answer_operator_query,
    build_evidence_package_export,
    get_operator_interaction,
    list_operator_interactions,
    operator_interaction_to_schema,
)
from app.services.video_repository import get_video_source

router = APIRouter(prefix="/operator", tags=["operator"], dependencies=[Depends(require_api_key)])
DbSession = Annotated[Session, Depends(get_db)]
Actor = Annotated[str, Depends(get_request_actor)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "/query", response_model=OperatorAssistantResponseRead, status_code=status.HTTP_201_CREATED
)
def post_operator_query(
    payload: OperatorQueryCreate, db: DbSession, actor: Actor
) -> OperatorAssistantResponseRead:
    if get_video_source(db, payload.source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video source not found.")
    job = create_processing_job(
        db,
        job_type="operator_query",
        source_id=payload.source_id,
        resource_type="operator_assistant_interaction",
        message="Operator query started.",
        metadata={"actor": actor},
    )
    try:
        interaction = answer_operator_query(db, payload, actor)
    except ValueError as exc:
        mark_job_error(db, job.id, str(exc))
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        mark_job_error(db, job.id, str(exc))
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    mark_job_completed(
        db,
        job.id,
        resource_id=interaction.id,
        progress_current=1,
        progress_total=1,
        message=f"Operator query {interaction.status}.",
    )
    return operator_interaction_to_schema(interaction)


@router.get("/queries", response_model=OperatorAssistantResponseList)
def get_operator_queries(
    db: DbSession, source_id: str | None = None, limit: Limit = 50
) -> OperatorAssistantResponseList:
    interactions = list_operator_interactions(db, source_id, limit)
    return OperatorAssistantResponseList(
        items=[operator_interaction_to_schema(interaction) for interaction in interactions]
    )


@router.get("/queries/{interaction_id}", response_model=OperatorAssistantResponseRead)
def get_operator_query(interaction_id: str, db: DbSession) -> OperatorAssistantResponseRead:
    interaction = get_operator_interaction(db, interaction_id)
    if interaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Operator interaction not found."
        )
    return operator_interaction_to_schema(interaction)


@router.get("/queries/{interaction_id}/evidence-package", response_model=EvidencePackageExport)
def export_operator_evidence_package(
    interaction_id: str, db: DbSession, actor: Actor
) -> EvidencePackageExport:
    interaction = get_operator_interaction(db, interaction_id)
    if interaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Operator interaction not found."
        )
    record_audit_event(
        db,
        actor=actor,
        action="operator_evidence_package_exported",
        resource_type="operator_assistant_interaction",
        resource_id=interaction.id,
        source_id=interaction.source_id,
        details={"export_version": "evidence_package_v1"},
    )
    audit_events = list_audit_events(db, source_id=interaction.source_id, limit=50)
    return build_evidence_package_export(
        interaction, [audit_event_to_schema(event) for event in audit_events]
    )
