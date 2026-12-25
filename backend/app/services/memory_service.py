"""Keeps prompts short by summarising older turns. The transcript is never cut."""

import logging
from dataclasses import dataclass

from app.core.exceptions import LLMError
from app.core.tracing import span
from app.llm.base import ChatMessage, LLMProvider
from app.llm.structured import complete_structured
from app.models.session import Session
from app.prompts.summary import SUMMARY_PROMPT
from app.schemas.llm_outputs import MemorySummary
from app.services.communication_analyzer import format_lines

logger = logging.getLogger(__name__)

MAX_TOKENS = 900
MAX_SUMMARY_CHARS = 900
MAX_FACTS = 10
MAX_FACT_CHARS = 120


@dataclass(frozen=True)
class Memory:
    summary: str
    facts: list[str]
    summarised_count: int  # messages from the start that the summary covers


class MemoryService:
    def __init__(self, llm: LLMProvider, model: str, window: int):
        self._llm = llm
        self._model = model
        self._window = window

    async def refresh(self, session: Session) -> Memory:
        """Summarise in batches once the unsummarised part outgrows the window.

        If summarising fails, the old memory is returned and every unsummarised
        message still reaches the model, so nothing is lost.
        """
        current = Memory(session.summary, session.facts, session.summarised_count)
        if len(session.messages) - session.summarised_count <= self._window:
            return current

        end = len(session.messages) - self._window // 2
        content = (
            f"Existing notes:\n{session.summary or '(none)'}\n"
            f"Existing facts: {'; '.join(session.facts) or '(none)'}\n\n"
            f"New lines:\n{format_lines(session.messages[session.summarised_count:end])}"
        )
        messages = [
            ChatMessage(role="system", content=SUMMARY_PROMPT),
            ChatMessage(role="user", content=content),
        ]
        with span("memory_summary", messages_covered=end) as run:
            try:
                result = await complete_structured(
                    self._llm, messages, MemorySummary, model=self._model, max_tokens=MAX_TOKENS
                )
            except LLMError as exc:
                logger.warning("summary_failed code=%s", exc.code)
                run.output(summarised=False)
                return current
            run.output(summarised=True, text=result.model_dump())
        return Memory(
            summary=result.summary[:MAX_SUMMARY_CHARS],
            facts=[f[:MAX_FACT_CHARS] for f in result.facts[:MAX_FACTS]],
            summarised_count=end,
        )
