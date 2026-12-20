import json
from collections import Counter

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import AnalystAnnotation, HistoricalRecord, IntelligenceReport, VisualObservation
from app.schemas import (
    IntelligenceReportEvidence,
    IntelligenceReportGenerate,
    IntelligenceReportRead,
)


def _format_category(category: str) -> str:
    return category.replace("_", " ")


def _build_observed_facts(observations: list[VisualObservation]) -> str:
    if not observations:
        return "No visual observations were available for this source."

    counts = Counter(observation.category for observation in observations)
    parts = [
        f"{count} {_format_category(category)} observation(s)"
        for category, count in sorted(counts.items())
    ]
    first_timestamp = min(observation.timestamp_seconds for observation in observations)
    last_timestamp = max(observation.timestamp_seconds for observation in observations)
    return (
        f"The selected source contains {len(observations)} reviewed observation(s): "
        f"{', '.join(parts)}. Observation timestamps span "
        f"{first_timestamp:.2f}s to {last_timestamp:.2f}s."
    )


def _build_historical_context(records: list[HistoricalRecord]) -> str:
    if not records:
        return "No matching historical records were found for the observed categories."

    categories = Counter(record.category for record in records)
    parts = [
        f"{count} {_format_category(category)} record(s)"
        for category, count in sorted(categories.items())
    ]
    return (
        f"Historical retrieval returned {len(records)} metadata-matched record(s): "
        f"{', '.join(parts)}. These records are supporting context only and do not prove intent."
    )


def _build_review_flags(observations: list[VisualObservation]) -> str:
    if not observations:
        return "No review flags can be generated without observations."

    statuses = Counter(observation.verification_status for observation in observations)
    flags: list[str] = []
    if statuses.get("unverified", 0):
        flags.append(f"{statuses['unverified']} observation(s) remain unverified")
    if statuses.get("needs_review", 0):
        flags.append(f"{statuses['needs_review']} observation(s) need analyst review")
    if statuses.get("rejected", 0):
        flags.append(
            f"{statuses['rejected']} rejected observation(s) should not support conclusions"
        )
    return "; ".join(flags) if flags else "No unresolved review flags in the selected observations."


def _build_uncertainty_notes(
    observations: list[VisualObservation], records: list[HistoricalRecord], include_unverified: bool
) -> str:
    notes = [
        "This report separates stored observations from contextual interpretation.",
        "All conclusions require human analyst review before operational use.",
    ]
    if include_unverified:
        notes.append("Unverified observations may be included and must be treated as provisional.")
    if not records:
        notes.append("Historical comparison is limited because no matching records were retrieved.")
    if any(observation.confidence < 0.5 for observation in observations):
        notes.append("At least one observation has confidence below 50% and needs careful review.")
    return " ".join(notes)


def _build_evidence(
    observations: list[VisualObservation],
    records: list[HistoricalRecord],
    annotations: list[AnalystAnnotation],
) -> list[IntelligenceReportEvidence]:
    evidence: list[IntelligenceReportEvidence] = []
    for observation in observations:
        evidence.append(
            IntelligenceReportEvidence(
                kind="observation",
                id=observation.id,
                label=(
                    f"{_format_category(observation.category)} at "
                    f"{observation.timestamp_seconds:.2f}s"
                ),
                reference=f"observation:{observation.id}",
            )
        )
    for record in records:
        evidence.append(
            IntelligenceReportEvidence(
                kind="historical_record",
                id=record.id,
                label=record.title,
                reference=f"historical_record:{record.id}",
            )
        )
    for annotation in annotations:
        evidence.append(
            IntelligenceReportEvidence(
                kind="annotation",
                id=annotation.id,
                label=annotation.note[:120],
                reference=annotation.analyst_name,
            )
        )
    return evidence


def _select_observations(
    db: Session, payload: IntelligenceReportGenerate
) -> list[VisualObservation]:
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


def generate_intelligence_report(
    db: Session, payload: IntelligenceReportGenerate
) -> IntelligenceReport:
    observations = _select_observations(db, payload)
    records = _select_historical_records(db, observations, payload.max_historical_records)
    annotations = _select_annotations(db, observations)
    evidence = _build_evidence(observations, records, annotations)
    verified_count = sum(
        1 for observation in observations if observation.verification_status == "verified"
    )
    observed_facts = _build_observed_facts(observations)
    historical_context = _build_historical_context(records)
    review_flags = _build_review_flags(observations)
    uncertainty_notes = _build_uncertainty_notes(observations, records, payload.include_unverified)
    summary = (
        f"Generated analyst-assistance report from {len(observations)} observation(s), "
        f"{verified_count} verified observation(s), and {len(records)} historical record(s)."
    )
    report = IntelligenceReport(
        source_id=payload.source_id,
        title="Evidence-grounded situational awareness summary",
        summary=summary,
        observed_facts=observed_facts,
        historical_context=historical_context,
        review_flags=review_flags,
        uncertainty_notes=uncertainty_notes,
        evidence_json=json.dumps([item.model_dump() for item in evidence]),
        generation_method="deterministic_v1",
        observation_count=len(observations),
        verified_observation_count=verified_count,
        historical_record_count=len(records),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def get_intelligence_report(db: Session, report_id: str) -> IntelligenceReport | None:
    return db.get(IntelligenceReport, report_id)


def list_intelligence_reports(
    db: Session, source_id: str | None = None, limit: int = 50
) -> list[IntelligenceReport]:
    statement: Select[tuple[IntelligenceReport]] = (
        select(IntelligenceReport)
        .order_by(IntelligenceReport.created_at.desc())
        .limit(limit)
    )
    if source_id is not None:
        statement = statement.where(IntelligenceReport.source_id == source_id)
    return list(db.scalars(statement).all())


def report_to_schema(report: IntelligenceReport) -> IntelligenceReportRead:
    evidence = [IntelligenceReportEvidence(**item) for item in json.loads(report.evidence_json)]
    return IntelligenceReportRead(
        id=report.id,
        source_id=report.source_id,
        title=report.title,
        summary=report.summary,
        observed_facts=report.observed_facts,
        historical_context=report.historical_context,
        review_flags=report.review_flags,
        uncertainty_notes=report.uncertainty_notes,
        evidence=evidence,
        generation_method=report.generation_method,
        observation_count=report.observation_count,
        verified_observation_count=report.verified_observation_count,
        historical_record_count=report.historical_record_count,
        created_at=report.created_at,
    )
