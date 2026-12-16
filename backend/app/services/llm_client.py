import json
from typing import Protocol

from app.schemas import AgentEvidencePacket


class LlmClient(Protocol):
    model_name: str

    def generate(self, messages: list[dict[str, str]]) -> str:
        ...


class DisabledLlmClient:
    model_name = "disabled"

    def generate(self, messages: list[dict[str, str]]) -> str:
        raise RuntimeError("LLM provider is disabled. Configure LLM_PROVIDER to generate drafts.")


class DeterministicDraftClient:
    model_name = "deterministic_mock"

    def generate(self, messages: list[dict[str, str]]) -> str:
        packet = AgentEvidencePacket.model_validate_json(messages[-1]["content"])
        observations = [item for item in packet.evidence if item.kind == "observation"]
        records = [item for item in packet.evidence if item.kind == "historical_record"]
        annotations = [item for item in packet.evidence if item.kind == "annotation"]
        primary_ids = [item.id for item in packet.evidence[:3]] or [packet.source.id]
        return json.dumps(
            {
                "summary": (
                    f"Draft generated from {len(observations)} observation(s), "
                    f"{len(records)} historical record(s), and {len(annotations)} annotation(s)."
                ),
                "analysis": (
                    "The current evidence packet supports an analyst-facing situational summary. "
                    "No intent or operational action is inferred."
                ),
                "observed_facts": [item.text for item in observations[:5]],
                "historical_comparison": [item.text for item in records[:5]],
                "uncertainty_notes": [
                    "AI-generated draft requires human review.",
                    "Historical matches are contextual and do not establish intent.",
                ],
                "citations": [
                    {
                        "claim": "Draft summary is based only on supplied evidence packet items.",
                        "evidence_ids": primary_ids,
                    }
                ],
                "unsupported_claims": [],
            }
        )


def create_llm_client(provider: str) -> LlmClient:
    if provider == "deterministic_mock":
        return DeterministicDraftClient()
    return DisabledLlmClient()
