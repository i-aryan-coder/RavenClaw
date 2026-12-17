import json

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AgentAnalysisDraft
from app.schemas import (
    AgentAnalysisDraftRead,
    AgentCitation,
    AgentDraftGenerate,
    AgentDraftReviewUpdate,
    AgentEvidenceItem,
)
from app.services.agent_context_builder import build_agent_evidence_packet
from app.services.audit_repository import record_audit_event
from app.services.llm_client import create_llm_client
from app.services.report_safety import validate_agent_output


def generate_agent_draft(db: Session, payload: AgentDraftGenerate) -> AgentAnalysisDraft:
    from app.services.video_repository import get_video_source

    source = get_video_source(db, payload.source_id)
    if source is None:
        raise ValueError("Video source not found.")

    packet = build_agent_evidence_packet(db, source, payload)
    client = create_llm_client(settings.llm_provider)
    raw_output = client.generate(
        [
            {
                "role": "system",
                "content": "Use only supplied evidence. Return strict JSON with citations.",
            },
            {"role": "user", "content": packet.model_dump_json()},
        ]
    )
    validation = validate_agent_output(raw_output, packet)
    output = validation.output
    status = "draft" if validation.is_valid else "needs_revision"

    draft = AgentAnalysisDraft(
        source_id=payload.source_id,
        base_report_id=payload.base_report_id,
        prompt_version="agent_v1",
        model_name=client.model_name,
        status=status,
        draft_summary=output.summary if output else "Draft generation failed validation.",
        draft_analysis=output.analysis if output else raw_output[:4000],
        observed_facts="\n".join(output.observed_facts) if output else "",
        historical_context="\n".join(output.historical_comparison) if output else "",
        uncertainty_notes="\n".join(output.uncertainty_notes) if output else "",
        citations_json=json.dumps(
            [item.model_dump() for item in output.citations] if output else []
        ),
        unsupported_claims_json=json.dumps(
            (output.unsupported_claims if output else []) + validation.errors
        ),
        evidence_json=json.dumps([item.model_dump() for item in packet.evidence]),
        review_status="pending",
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


def get_agent_draft(db: Session, draft_id: str) -> AgentAnalysisDraft | None:
    return db.get(AgentAnalysisDraft, draft_id)


def list_agent_drafts(
    db: Session, source_id: str | None = None, limit: int = 50
) -> list[AgentAnalysisDraft]:
    statement: Select[tuple[AgentAnalysisDraft]] = (
        select(AgentAnalysisDraft)
        .order_by(AgentAnalysisDraft.created_at.desc())
        .limit(limit)
    )
    if source_id is not None:
        statement = statement.where(AgentAnalysisDraft.source_id == source_id)
    return list(db.scalars(statement).all())


def update_agent_draft_review(
    db: Session, draft: AgentAnalysisDraft, payload: AgentDraftReviewUpdate
) -> AgentAnalysisDraft:
    from app.models import utc_now

    previous_status = draft.review_status
    draft.review_status = payload.review_status
    draft.status = payload.review_status if payload.review_status != "pending" else draft.status
    draft.reviewed_by = payload.reviewed_by
    draft.review_note = payload.review_note
    draft.reviewed_at = utc_now()
    record_audit_event(
        db,
        actor=payload.reviewed_by,
        action="agent_draft_reviewed",
        resource_type="agent_analysis_draft",
        resource_id=draft.id,
        source_id=draft.source_id,
        details={
            "previous_status": previous_status,
            "review_status": payload.review_status,
            "review_note": payload.review_note,
        },
    )
    db.commit()
    db.refresh(draft)
    return draft


def draft_to_schema(draft: AgentAnalysisDraft) -> AgentAnalysisDraftRead:
    citations = [AgentCitation(**item) for item in json.loads(draft.citations_json)]
    evidence = [AgentEvidenceItem(**item) for item in json.loads(draft.evidence_json)]
    unsupported_claims = [str(item) for item in json.loads(draft.unsupported_claims_json)]
    return AgentAnalysisDraftRead(
        id=draft.id,
        source_id=draft.source_id,
        base_report_id=draft.base_report_id,
        prompt_version=draft.prompt_version,
        model_name=draft.model_name,
        status=draft.status,
        draft_summary=draft.draft_summary,
        draft_analysis=draft.draft_analysis,
        observed_facts=draft.observed_facts,
        historical_context=draft.historical_context,
        uncertainty_notes=draft.uncertainty_notes,
        citations=citations,
        unsupported_claims=unsupported_claims,
        evidence=evidence,
        review_status=draft.review_status,
        reviewed_by=draft.reviewed_by,
        review_note=draft.review_note,
        created_at=draft.created_at,
        reviewed_at=draft.reviewed_at,
    )
