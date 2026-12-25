from app.core.tracing import span
from app.llm.base import ChatMessage, LLMProvider
from app.llm.structured import complete_structured
from app.models.conversation import Message, Speaker
from app.prompts.communication_analysis import ANALYSIS_PROMPT
from app.schemas.llm_outputs import TurnAnalysis

CONTEXT_MESSAGES = 6
MAX_TOKENS = 700


def format_lines(messages: list[Message]) -> str:
    return "\n".join(
        f"{m.speaker.value.title()}: {m.text}" for m in messages
        if m.in_roleplay and m.speaker != Speaker.SYSTEM
    )


class CommunicationAnalyzer:
    def __init__(self, llm: LLMProvider, model: str):
        self._llm = llm
        self._model = model

    async def analyze(self, history: list[Message], student_text: str) -> TurnAnalysis:
        content = (
            f"Earlier lines:\n{format_lines(history[-CONTEXT_MESSAGES:])}\n\n"
            f"LATEST student message:\n{student_text}"
        )
        messages = [
            ChatMessage(role="system", content=ANALYSIS_PROMPT),
            ChatMessage(role="user", content=content),
        ]
        with span("communication_analysis", text={"student": student_text}) as run:
            result = await complete_structured(
                self._llm, messages, TurnAnalysis, model=self._model, max_tokens=MAX_TOKENS
            )
            run.output(**result.model_dump())
            return result
