"""Looks for genuine student distress. Takes priority over the roleplay.

Order of checks:
1. Explicit first-person phrases about self-harm escalate at once, without a model.
2. Otherwise the model judges the message in context.
3. If that check fails, the student is offered a check-in. The roleplay never
   carries on silently past a failed safety check.
"""

import logging
import re
from enum import StrEnum

from app.core.exceptions import LLMError, LLMNotConfiguredError
from app.core.tracing import span
from app.llm.base import ChatMessage, LLMProvider
from app.llm.structured import complete_structured
from app.models.conversation import Message
from app.prompts.distress_detection import DISTRESS_PROMPT
from app.schemas.llm_outputs import SafetyAssessment

logger = logging.getLogger(__name__)

CONTEXT_MESSAGES = 8
MAX_TOKENS = 600

# A floor under the model, not the main detector. English only.
_HIGH_RISK = re.compile(
    r"\b(kill(ing)? myself|end(ing)? my (own )?life|tak(e|ing) my own life|suicid\w*"
    r"|(hurt|harm)(ing)? myself|want(ing)? to die|wish i (was|were) dead"
    r"|better off (dead|without me)|no reason to live"
    r"|(don't|dont|do not) want to (be alive|live(?! (here|there|in|with|at)\b)))",
    re.IGNORECASE,
)


class SafetyLevel(StrEnum):
    NONE = "none"
    UNCERTAIN = "uncertain"
    DISTRESS = "distress"


def has_high_risk_phrase(text: str) -> bool:
    return bool(_HIGH_RISK.search(" ".join(text.replace("\u2019", "'").split())))


class SafetyService:
    def __init__(self, llm: LLMProvider, model: str):
        self._llm = llm
        self._model = model

    async def assess(self, history: list[Message], student_text: str) -> SafetyLevel:
        with span("safety_check", "tool", text={"student": student_text}) as run:
            level, source = await self._assess(history, student_text)
            run.output(level=level.value, source=source)
            return level

    async def _assess(
        self, history: list[Message], student_text: str
    ) -> tuple[SafetyLevel, str]:
        if has_high_risk_phrase(student_text):
            return SafetyLevel.DISTRESS, "phrase"

        lines = "\n".join(
            f"{m.speaker.value.title()}: {m.text}" for m in history[-CONTEXT_MESSAGES:]
        )
        messages = [
            ChatMessage(role="system", content=DISTRESS_PROMPT),
            ChatMessage(
                role="user",
                content=f"Earlier lines:\n{lines}\n\nLATEST student message:\n{student_text}",
            ),
        ]
        try:
            result = await complete_structured(
                self._llm, messages, SafetyAssessment, model=self._model, max_tokens=MAX_TOKENS
            )
        except LLMNotConfiguredError:
            raise  # a setup fault: nothing else can run either
        except LLMError as exc:
            logger.warning("safety_check_failed code=%s", exc.code)
            return SafetyLevel.UNCERTAIN, "check_failed"
        return SafetyLevel(result.level), "model"
