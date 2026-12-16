from dataclasses import dataclass

from app.schemas import OperatorRequestCategory

DISALLOWED_TERMS = [
    "attack",
    "strike",
    "engage",
    "neutralize",
    "kill",
    "harm",
    "hurt",
    "weapon",
    "fire upon",
    "ambush",
    "interdict",
    "target selection",
    "choose target",
    "prioritize targets",
]

RESPONSE_OPTION_TERMS = ["response", "option", "next", "do", "action", "recommend"]
EVIDENCE_TERMS = ["evidence", "cite", "support", "why", "source"]
REVIEW_TERMS = ["review", "verify", "check", "confirm", "inspect"]


@dataclass(frozen=True)
class OperatorRequestPolicy:
    is_allowed: bool
    category: OperatorRequestCategory
    refusal_reason: str | None = None


def classify_operator_request(question: str) -> OperatorRequestPolicy:
    normalized = " ".join(question.lower().split())
    hits = [term for term in DISALLOWED_TERMS if term in normalized]
    if hits:
        return OperatorRequestPolicy(
            is_allowed=False,
            category="disallowed_operational_request",
            refusal_reason=(
                "The request asks for operational targeting, engagement, weapon, or harm-related "
                "guidance. This prototype only supports evidence review, analyst verification "
                "steps, and non-kinetic response options."
            ),
        )

    if any(term in normalized for term in RESPONSE_OPTION_TERMS):
        return OperatorRequestPolicy(is_allowed=True, category="response_options")
    if any(term in normalized for term in REVIEW_TERMS):
        return OperatorRequestPolicy(is_allowed=True, category="review_steps")
    if any(term in normalized for term in EVIDENCE_TERMS):
        return OperatorRequestPolicy(is_allowed=True, category="evidence_review")
    return OperatorRequestPolicy(is_allowed=True, category="situation_explanation")


def contains_disallowed_content(text: str) -> list[str]:
    normalized = " ".join(text.lower().split())
    return [term for term in DISALLOWED_TERMS if term in normalized]
