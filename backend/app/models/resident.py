"""The resident persona and her server-controlled emotional state."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Mood(StrEnum):
    HESITANT = "hesitant"
    UNEASY = "uneasy"
    UPSET = "upset"
    REASSURED = "reassured"


class Consent(StrEnum):
    REFUSING = "refusing"
    HESITANT = "hesitant"
    WILLING = "willing"


class ResidentState(BaseModel):
    """Changed only by the rules in services/resident_state.py."""

    model_config = ConfigDict(validate_assignment=True)

    trust: int = Field(default=40, ge=0, le=100)
    comfort: int = Field(default=40, ge=0, le=100)
    mood: Mood = Mood.HESITANT
    consent: Consent = Consent.HESITANT
    concern_acknowledged: bool = False
    calm_turns: int = Field(default=2, ge=0)  # student turns since any pressure
    lost_trust: int = Field(default=0, ge=0)
    lost_comfort: int = Field(default=0, ge=0)


class Persona(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    age: int = Field(ge=18)
    scenario: str
    opening_line: str
    fallback_line: str
    refusal_line: str
    traits: list[str]
    concerns: list[str]
    speaking_style: list[str]
