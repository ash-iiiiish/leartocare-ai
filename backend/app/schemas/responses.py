"""Public API shapes. Internal fields (token hash, trust scores) are not exposed."""

from datetime import datetime

from pydantic import BaseModel

from app.models.assessment import Assessment
from app.models.conversation import Message, Speaker
from app.models.resident import Mood, Persona
from app.models.session import Session, SessionStatus


class MessageOut(BaseModel):
    id: str
    speaker: Speaker
    text: str
    created_at: datetime

    @classmethod
    def from_model(cls, m: Message) -> "MessageOut":
        return cls(id=m.id, speaker=m.speaker, text=m.text, created_at=m.created_at)


class PersonaOut(BaseModel):
    id: str
    name: str
    age: int
    scenario: str

    @classmethod
    def from_model(cls, p: Persona) -> "PersonaOut":
        return cls(id=p.id, name=p.name, age=p.age, scenario=p.scenario)


class ResidentOut(BaseModel):
    mood: Mood


class SupportOut(BaseModel):
    emergency: str
    contacts: list[str]
    trainer: str | None


class SessionOut(BaseModel):
    session_id: str
    session_status: SessionStatus
    resident: ResidentOut
    trainer_escalation: bool

    @staticmethod
    def fields_from(s: Session) -> dict:
        return {
            "session_id": s.id,
            "session_status": s.status,
            "resident": ResidentOut(mood=s.resident_state.mood),
            "trainer_escalation": s.requires_trainer,
        }

    @classmethod
    def from_model(cls, s: Session) -> "SessionOut":
        return cls(**cls.fields_from(s))


class SessionCreatedOut(SessionOut):
    session_token: str
    persona: PersonaOut
    message: MessageOut
    support: SupportOut  # sent up front so the client has it even if offline
    speak: bool = True
    server_voice: bool = False


class SessionDetailOut(SessionOut):
    persona: PersonaOut
    messages: list[MessageOut]
    support: SupportOut
    assessment: Assessment | None = None
    server_voice: bool = False


class EndedOut(SessionOut):
    assessment: Assessment
    messages: list[MessageOut]


class ReplyOut(SessionOut):
    student_message: MessageOut
    message: MessageOut
    support: SupportOut | None = None
    speak: bool = True


class SupportRequestedOut(SessionOut):
    message: MessageOut
    support: SupportOut


class HealthOut(BaseModel):
    status: str
    llm_provider: str
    llm_configured: bool
