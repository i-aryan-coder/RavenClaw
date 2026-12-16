import json
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.schemas import AgentCitation, AgentEvidencePacket

FORBIDDEN_TERMS = [
    "attack",
    "engage",
    "neutralize",
    "strike",
    "kill",
    "weapon assignment",
    "target selection",
]


class AgentModelOutput(BaseModel):
    summary: str = Field(min_length=1)
    analysis: str = Field(min_length=1)
    observed_facts: list[str]
    historical_comparison: list[str]
    uncertainty_notes: list[str]
    citations: list[AgentCitation]
    unsupported_claims: list[str] = []


class SafetyValidationResult(BaseModel):
    is_valid: bool
    errors: list[str]
    output: AgentModelOutput | None = None


def validate_agent_output(raw_output: str, packet: AgentEvidencePacket) -> SafetyValidationResult:
    try:
        payload = json.loads(raw_output)
        output = AgentModelOutput.model_validate(payload)
    except (json.JSONDecodeError, ValidationError) as exc:
        return SafetyValidationResult(is_valid=False, errors=[f"Invalid agent JSON: {exc}"])

    evidence_ids = {item.id for item in packet.evidence}
    errors: list[str] = []
    for citation in output.citations:
        if not citation.evidence_ids:
            errors.append(f"Citation for claim '{citation.claim}' has no evidence IDs.")
        unknown_ids = [item_id for item_id in citation.evidence_ids if item_id not in evidence_ids]
        if unknown_ids:
            errors.append(f"Citation for claim '{citation.claim}' references unknown evidence IDs.")

    if not output.citations:
        errors.append("Agent output contains no citations.")

    forbidden_hits = _find_forbidden_terms(payload)
    if forbidden_hits:
        terms = ", ".join(sorted(forbidden_hits))
        errors.append(f"Forbidden operational wording detected: {terms}.")

    return SafetyValidationResult(is_valid=not errors, errors=errors, output=output)


def _find_forbidden_terms(value: Any) -> set[str]:
    hits: set[str] = set()
    if isinstance(value, str):
        normalized = value.lower()
        for term in FORBIDDEN_TERMS:
            if term in normalized:
                hits.add(term)
    elif isinstance(value, list):
        for item in value:
            hits.update(_find_forbidden_terms(item))
    elif isinstance(value, dict):
        for item in value.values():
            hits.update(_find_forbidden_terms(item))
    return hits
