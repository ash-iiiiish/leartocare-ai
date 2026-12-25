"""Turns the conversation so far into Margaret's next line."""

import logging

from pydantic import ValidationError

from app.core.tracing import span
from app.llm.base import ChatMessage, LLMProvider
from app.models.conversation import Message, Speaker
from app.models.resident import Consent, Persona, ResidentState
from app.prompts.margaret import build_system_prompt
from app.schemas.llm_outputs import ResidentReply
from app.services.consent_guard import sounds_like_agreement
from app.services.memory_service import Memory
from app.services.reply_guard import clean_reply

logger = logging.getLogger(__name__)

MAX_TOKENS = 800  # includes the model's reasoning tokens
TEMPERATURE = 0.7


class CharacterService:
    def __init__(self, llm: LLMProvider, model: str):
        self._llm = llm
        self._model = model

    async def reply(
        self,
        persona: Persona,
        state: ResidentState,
        memory: Memory,
        history: list[Message],
        student_text: str,
    ) -> str:
        """Provider failures propagate. Unusable output, or agreement the state
        does not allow, is retried once and then replaced by a scripted line."""
        system = build_system_prompt(persona, state, memory.summary, memory.facts)
        messages = [ChatMessage(role="system", content=system)]
        for m in history[memory.summarised_count :]:
            if m.in_roleplay and m.speaker != Speaker.SYSTEM:
                role = "assistant" if m.speaker == Speaker.MARGARET else "user"
                messages.append(ChatMessage(role=role, content=m.text))
        messages.append(ChatMessage(role="user", content=student_text))

        may_agree = state.consent == Consent.WILLING
        fallback = persona.fallback_line
        with span(
            "character_reply", consent=state.consent.value, mood=state.mood.value,
            text={"student": student_text},
        ) as run:
            for attempt in (1, 2):
                raw = await self._llm.complete(
                    messages,
                    model=self._model,
                    max_tokens=MAX_TOKENS,
                    temperature=TEMPERATURE,
                    output=ResidentReply,
                )
                with span("reply_guard", "tool", attempt=attempt, may_agree=may_agree) as guard:
                    rejected = "unusable"
                    try:
                        result = ResidentReply.model_validate_json(raw)
                    except ValidationError:
                        text = None
                    else:
                        text = clean_reply(result.reply, persona.name)
                        if (
                            text
                            and not may_agree
                            and (result.agrees_to_personal_care or sounds_like_agreement(text))
                        ):
                            text = None
                            fallback = persona.refusal_line
                            rejected = "consent_not_given"
                    guard.output(accepted=bool(text), reason=None if text else rejected)
                if text:
                    run.output(attempts=attempt, scripted=False, text={"reply": text})
                    return text
                logger.warning("reply_rejected attempt=%d", attempt)
            run.output(attempts=2, scripted=True, text={"reply": fallback})
            return fallback
