"""Session aggregate and its allowed status changes."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.models.assessment import Assessment
from app.models.conversation import InputMode, Message, Speaker
from app.models.resident import ResidentState


class SessionStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"  # paused by the student
    CHECK_IN = "check_in"  # safety service was unsure
    ESCALATED = "escalated"  # distress detected; the roleplay cannot resume
    ENDED = "ended"


S = SessionStatus

ALLOWED_TRANSITIONS: dict[SessionStatus, frozenset[SessionStatus]] = {
    S.ACTIVE: frozenset({S.PAUSED, S.CHECK_IN, S.ESCALATED, S.ENDED}),
    S.PAUSED: frozenset({S.ACTIVE, S.CHECK_IN, S.ESCALATED, S.ENDED}),
    S.CHECK_IN: frozenset({S.ACTIVE, S.ESCALATED, S.ENDED}),
    S.ESCALATED: frozenset({S.ENDED}),
    S.ENDED: frozenset(),
}


class Session(BaseModel):
    id: str
    token_hash: str
    persona_id: str
    created_at: datetime
    last_active_at: datetime
    status: SessionStatus = SessionStatus.ACTIVE
    requires_trainer: bool = False
    messages: list[Message] = Field(default_factory=list)
    resident_state: ResidentState = Field(default_factory=ResidentState)
    summary: str = ""
    facts: list[str] = Field(default_factory=list)
    summarised_count: int = 0
    assessment: Assessment | None = None

    def add_message(
        self,
        speaker: Speaker,
        text: str,
        now: datetime,
        input_mode: InputMode | None = None,
        client_message_id: str | None = None,
        in_roleplay: bool = True,
    ) -> Message:
        seq = len(self.messages) + 1
        message = Message(
            id=f"m{seq}",
            seq=seq,
            speaker=speaker,
            text=text,
            created_at=now,
            input_mode=input_mode,
            client_message_id=client_message_id,
            in_roleplay=in_roleplay,
        )
        self.messages.append(message)
        return message
