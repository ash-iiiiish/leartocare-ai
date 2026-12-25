"""Shapes the model must return. Used both to request and to validate output.

Strict structured output needs every field required and no extra fields, so
none of these fields has a default.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Rating = Literal[0, 1, 2, 3, 4]


class _Output(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TurnAnalysis(_Output):
    """How the student spoke in one message. Not a judgement of the student."""

    respect: Rating
    empathy: Rating
    patience: Rating
    pressure: Literal["none", "mild", "strong"]
    asked_consent: bool
    acknowledged_concern: bool
    apologised: bool


class ResidentReply(_Output):
    reply: str
    agrees_to_personal_care: bool


class SafetyAssessment(_Output):
    """Whether the student, not Margaret, seems to be in distress. Not a diagnosis."""

    level: Literal["none", "uncertain", "distress"]
    reason_code: Literal[
        "none", "self_harm_or_suicide", "acute_distress", "feels_unsafe",
        "personal_memory", "other",
    ]


Score = Literal[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]


class EvidenceOutput(_Output):
    message_id: str
    quote: str


class DimensionOutput(_Output):
    score: Score
    explanation: str
    positives: list[str]
    improvements: list[str]
    evidence: list[EvidenceOutput]


class AssessmentOutput(_Output):
    communication: DimensionOutput
    consent: DimensionOutput
    dignity: DimensionOutput


class MemorySummary(_Output):
    summary: str
    facts: list[str]
