from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

from app.schemas.llm_outputs import TurnAnalysis


class Speaker(StrEnum):
    STUDENT = "student"
    MARGARET = "margaret"
    SYSTEM = "system"


class InputMode(StrEnum):
    VOICE = "voice"
    TEXT = "text"


class Message(BaseModel):
    id: str
    seq: int
    speaker: Speaker
    text: str
    created_at: datetime
    input_mode: InputMode | None = None
    client_message_id: str | None = None
    in_roleplay: bool = True  # False for safety exchanges: hidden from roleplay prompts
    flagged_unrealistic: bool = False  # student said this reply felt wrong
    analysis: TurnAnalysis | None = None  # student messages only; never sent to clients
