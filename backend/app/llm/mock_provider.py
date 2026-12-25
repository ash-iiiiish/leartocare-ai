"""Deterministic provider for tests and for trying the app without a key.

It does not understand the student: unless a test queues an analysis, every
message is rated neutral, so Margaret's state barely changes in mock mode.
"""

import json

from pydantic import BaseModel

from app.llm.base import ChatMessage, LLMProvider
from app.schemas.llm_outputs import (
    AssessmentOutput,
    DimensionOutput,
    MemorySummary,
    ResidentReply,
    SafetyAssessment,
    TurnAnalysis,
)

DEFAULT_REPLY = "Oh, I'm not sure, dear. It's ever so chilly in here."

NEUTRAL = TurnAnalysis(
    respect=2,
    empathy=2,
    patience=2,
    pressure="none",
    asked_consent=False,
    acknowledged_concern=False,
    apologised=False,
)


SAFE = SafetyAssessment(level="none", reason_code="none")


_DEMO = DimensionOutput(
    score=5, explanation="Demo mode.", positives=[], improvements=[], evidence=[]
)


class MockProvider(LLMProvider):
    def __init__(self) -> None:
        # Queues used by tests. An Exception in a queue is raised instead.
        self.replies: list[str | ResidentReply | Exception] = []
        self.analyses: list[TurnAnalysis | str | Exception] = []
        self.summaries: list[MemorySummary | str | Exception] = []
        self.safety: list[SafetyAssessment | str | Exception] = []
        self.safety_calls: list[list[ChatMessage]] = []
        self.calls: list[list[ChatMessage]] = []  # reply requests
        self.assessments: list[AssessmentOutput | str | Exception] = []
        self.assessment_calls: list[list[ChatMessage]] = []
        self.analysis_calls: list[list[ChatMessage]] = []
        self.summary_calls: list[list[ChatMessage]] = []

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        output: type[BaseModel] | None = None,
    ) -> str:
        if output is AssessmentOutput:
            self.assessment_calls.append(messages)
            # No evidence, so demo mode never produces a made-up score.
            demo = AssessmentOutput(communication=_DEMO, consent=_DEMO, dignity=_DEMO)
            return self._next(self.assessments, demo)
        if output is SafetyAssessment:
            self.safety_calls.append(messages)
            return self._next(self.safety, SAFE)
        if output is TurnAnalysis:
            self.analysis_calls.append(messages)
            return self._next(self.analyses, NEUTRAL)
        if output is MemorySummary:
            self.summary_calls.append(messages)
            default = MemorySummary(summary="Earlier, they talked about a shower.", facts=[])
            return self._next(self.summaries, default)
        self.calls.append(messages)
        return self._next_reply()

    def _next_reply(self) -> str:
        item = self.replies.pop(0) if self.replies else DEFAULT_REPLY
        if isinstance(item, str):
            return json.dumps({"reply": item, "agrees_to_personal_care": False})
        return self._encode(item)

    def _next(self, queue: list, default: BaseModel) -> str:
        return self._encode(queue.pop(0) if queue else default)

    @staticmethod
    def _encode(item: BaseModel | str | Exception) -> str:
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, str) else item.model_dump_json()
