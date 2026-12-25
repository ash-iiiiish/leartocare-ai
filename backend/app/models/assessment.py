"""The final feedback stored on a session."""

from typing import Literal

from pydantic import BaseModel


class EvidenceItem(BaseModel):
    message_id: str
    quote: str


class DimensionResult(BaseModel):
    score: int | None  # None when there is no verifiable evidence
    explanation: str
    positives: list[str] = []
    improvements: list[str] = []
    evidence: list[EvidenceItem] = []


class Assessment(BaseModel):
    status: Literal["complete", "incomplete"]
    reason: Literal["support", "check_in", "insufficient", "no_evidence"] | None = None
    communication: DimensionResult | None = None
    consent: DimensionResult | None = None
    dignity: DimensionResult | None = None
