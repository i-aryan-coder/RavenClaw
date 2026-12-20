import json

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import (
    AnalystAnnotation,
    HistoricalRecord,
    IntelligenceReport,
    VideoSource,
    VisualObservation,
)
from app.schemas import AgentDraftGenerate, AgentEvidenceItem, AgentEvidencePacket, VideoSourceRead
from app.services.video_repository import get_latest_video_frame, source_to_schema

FORBIDDEN_OUTPUTS = [
    "target selection",
    "attack recommendation",
    "engagement decision",
    "weapon assignment",
    "hostile intent assertion without evidence",
]
ALLOWED_CATEGORIES = ["vehicle_like", "person_like", "unknown_object"]


def build_agent_evidence_packet(
    db: Session, source: VideoSource, payload: AgentDraftGenerate
) -> AgentEvidencePacket:
    observations = _select_observations(db, payload)
    records = _select_historical_records(db, observations, payload.max_historical_records)
    annotations = _select_annotations(db, observations)
    base_report = (
        db.get(IntelligenceReport, payload.base_report_id) if payload.base_report_id else None
    )

    evidence: list[AgentEvidenceItem] = [
        AgentEvidenceItem(
            kind="source",
            id=source.id,
            label=source.name,
            text=(
                f"Source type {source.source_type}; status {source.status}; "
                f"{source.extracted_frame_count} extracted frame(s)."
            ),
            reference=f"source:{source.id}",
        )
    ]
    evidence.extend(_observation_evidence(observations))
    evidence.extend(_historical_record_evidence(records))
    evidence.extend(_annotation_evidence(annotations))
    if base_report is not None:
        evidence.append(
            AgentEvidenceItem(
                kind="report",
                id=base_report.id,
                label=base_report.title,
                text=json.dumps(
                    {
                        "summary": base_report.summary,
                        "observed_facts": base_report.observed_facts,
                        "historical_context": base_report.historical_context,
                        "review_flags": base_report.review_flags,
                        "uncertainty_notes": base_report.uncertainty_notes,
                    }
                ),
                reference=base_report.generation_method,
            )
        )

    return AgentEvidencePacket(
        source=_safe_source_schema(source, db),
        evidence=evidence,
        constraints={
            "allowed_categories": ALLOWED_CATEGORIES,
            "forbidden_outputs": FORBIDDEN_OUTPUTS,
        },
    )


def _safe_source_schema(source: VideoSource, db: Session) -> VideoSourceRead:
    source_schema = source_to_schema(source, get_latest_video_frame(db, source.id))
    return source_schema.model_copy(update={"uri": f"source:{source.id}"})


def _select_observations(db: Session, payload: AgentDraftGenerate) -> list[VisualObservation]:
    statement: Select[tuple[VisualObservation]] = (
        select(VisualObservation)
        .where(VisualObservation.source_id == payload.source_id)
        .order_by(VisualObservation.timestamp_seconds.asc(), VisualObservation.confidence.desc())
        .limit(payload.max_observations)
    )
    if not payload.include_unverified:
        statement = statement.where(VisualObservation.verification_status == "verified")
    return list(db.scalars(statement).all())


def _select_historical_records(
    db: Session, observations: list[VisualObservation], limit: int
) -> list[HistoricalRecord]:
    if not observations or limit == 0:
        return []
    categories = sorted({observation.category for observation in observations})
    statement: Select[tuple[HistoricalRecord]] = (
        select(HistoricalRecord)
        .where(HistoricalRecord.category.in_(categories))
        .order_by(HistoricalRecord.confidence.desc(), HistoricalRecord.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def _select_annotations(
    db: Session, observations: list[VisualObservation]
) -> list[AnalystAnnotation]:
    observation_ids = [observation.id for observation in observations]
    if not observation_ids:
        return []
    statement: Select[tuple[AnalystAnnotation]] = (
        select(AnalystAnnotation)
        .where(AnalystAnnotation.observation_id.in_(observation_ids))
        .order_by(AnalystAnnotation.created_at.desc())
    )
    return list(db.scalars(statement).all())


def _observation_evidence(observations: list[VisualObservation]) -> list[AgentEvidenceItem]:
    return [
        AgentEvidenceItem(
            kind="observation",
            id=observation.id,
            label=f"{observation.category} at {observation.timestamp_seconds:.2f}s",
            text=(
                f"Category {observation.category}; label {observation.label}; "
                f"confidence {observation.confidence:.2f}; "
                f"verification {observation.verification_status}; frame {observation.frame_index}."
            ),
            reference=f"observation:{observation.id}",
        )
        for observation in observations
    ]


def _historical_record_evidence(records: list[HistoricalRecord]) -> list[AgentEvidenceItem]:
    return [
        AgentEvidenceItem(
            kind="historical_record",
            id=record.id,
            label=record.title,
            text=(
                f"Category {record.category}; confidence {record.confidence:.2f}; "
                f"verification {record.verification_status}. {record.description}"
            ),
            reference=f"historical_record:{record.id}",
        )
        for record in records
    ]


def _annotation_evidence(annotations: list[AnalystAnnotation]) -> list[AgentEvidenceItem]:
    return [
        AgentEvidenceItem(
            kind="annotation",
            id=annotation.id,
            label=f"Annotation by {annotation.analyst_name}",
            text=annotation.note,
            reference=annotation.analyst_name,
        )
        for annotation in annotations
    ]
