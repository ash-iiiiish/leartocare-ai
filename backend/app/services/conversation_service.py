"""One student turn: check, generate, then record both lines together."""

import asyncio
import logging
from datetime import UTC, datetime
from weakref import WeakValueDictionary

from app.core.exceptions import DuplicateMessageError, InvalidTransitionError, TurnLimitError
from app.core.tracing import span
from app.models.conversation import InputMode, Message, Speaker
from app.models.session import ALLOWED_TRANSITIONS, Session, SessionStatus
from app.services import safety_messages
from app.services.character_service import CharacterService
from app.services.communication_analyzer import CommunicationAnalyzer
from app.services.memory_service import MemoryService
from app.services.persona_registry import PersonaRegistry
from app.services.resident_state import update_state
from app.services.safety_service import SafetyLevel, SafetyService
from app.services.session_service import SessionService


logger = logging.getLogger(__name__)


class ConversationService:
    def __init__(
        self,
        sessions: SessionService,
        personas: PersonaRegistry,
        safety: SafetyService,
        analyzer: CommunicationAnalyzer,
        character: CharacterService,
        memory: MemoryService,
        max_student_turns: int,
    ):
        self._sessions = sessions
        self._personas = personas
        self._safety = safety
        self._analyzer = analyzer
        self._character = character
        self._memory = memory
        self._max_turns = max_student_turns
        self._locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    def lock(self, session_id: str) -> asyncio.Lock:
        """One lock per session, shared with anything that must not overlap a turn."""
        return self._locks.setdefault(session_id, asyncio.Lock())

    async def send_message(
        self,
        session_id: str,
        token: str | None,
        text: str,
        input_mode: InputMode,
        client_message_id: str,
    ) -> tuple[Session, Message, Message]:
        """Return (session, student message, reply).

        Nothing is recorded if generation fails, so the client can safely retry
        with the same client_message_id.
        """
        self._sessions.get(session_id, token)  # authorise before allocating a lock
        async with self.lock(session_id):
            session = self._sessions.get(session_id, token)
            previous = self._find_turn(session, client_message_id)
            if previous:
                if previous[0].text != text:
                    raise DuplicateMessageError()
                return session, *previous
            self._require_active(session)

            with span(
                "conversation_turn",
                text={"student": text},
                metadata={"thread_id": session.id},
                input_mode=str(input_mode),
            ) as run:
                result = await self._turn(
                    session, token, text, input_mode, client_message_id
                )
                updated, _, reply = result
                run.output(
                    session_status=updated.status.value,
                    speaker=reply.speaker.value,
                    text={"reply": reply.text},
                )
                return result

    async def _turn(
        self,
        session: Session,
        token: str | None,
        text: str,
        input_mode: InputMode,
        client_message_id: str,
    ) -> tuple[Session, Message, Message]:
        session_id = session.id
        # Analysis runs alongside the safety check and is dropped if that flags.
        analysis_task = asyncio.create_task(
            self._analyzer.analyze(session.messages, text)
        )
        try:
            level = await self._safety.assess(session.messages, text)
            if level != SafetyLevel.NONE:
                return self._record_safety(
                    session_id, token, text, input_mode, client_message_id, level
                )
            # Checked after safety, so a limit never blocks a cry for help.
            turns = sum(m.speaker == Speaker.STUDENT for m in session.messages)
            if turns >= self._max_turns:
                raise TurnLimitError()
            analysis = await analysis_task
        finally:
            analysis_task.cancel()
            await asyncio.gather(analysis_task, return_exceptions=True)

        persona = self._personas.get(session.persona_id)
        with span("resident_state", "tool", pressure=analysis.pressure) as step:
            state = update_state(session.resident_state, analysis)
            step.output(
                trust=state.trust,
                comfort=state.comfort,
                mood=state.mood.value,
                consent=state.consent.value,
            )
        memory = await self._memory.refresh(session)
        reply_text = await self._character.reply(
            persona, state, memory, session.messages, text
        )

        # The session may have been paused or ended while we waited.
        session = self._sessions.get(session_id, token)
        self._require_active(session)
        now = datetime.now(UTC)
        student = session.add_message(
            Speaker.STUDENT, text, now, input_mode, client_message_id
        )
        student.analysis = analysis
        reply = session.add_message(Speaker.MARGARET, reply_text, now)
        session.resident_state = state
        session.summary = memory.summary
        session.facts = memory.facts
        session.summarised_count = memory.summarised_count
        self._sessions.save(session)
        return session, student, reply

    def _record_safety(
        self,
        session_id: str,
        token: str | None,
        text: str,
        input_mode: InputMode,
        client_message_id: str,
        level: SafetyLevel,
    ) -> tuple[Session, Message, Message]:
        """Leave the roleplay. Applies even if the session was paused meanwhile."""
        session = self._sessions.get(session_id, token)
        distress = level == SafetyLevel.DISTRESS
        now = datetime.now(UTC)
        student = session.add_message(
            Speaker.STUDENT, text, now, input_mode, client_message_id, in_roleplay=False
        )
        reply = session.add_message(
            Speaker.SYSTEM,
            safety_messages.DISTRESS if distress else safety_messages.CHECK_IN,
            now,
            in_roleplay=False,
        )
        target = SessionStatus.ESCALATED if distress else SessionStatus.CHECK_IN
        if target in ALLOWED_TRANSITIONS[session.status]:
            session.status = target
        if distress:
            session.requires_trainer = True
            logger.warning("trainer_attention_required id=%s", session.id)
        self._sessions.save(session)
        return session, student, reply

    @staticmethod
    def _require_active(session: Session) -> None:
        if session.status != SessionStatus.ACTIVE:
            raise InvalidTransitionError(
                f"Messages cannot be sent while the session is '{session.status}'."
            )

    @staticmethod
    def _find_turn(session: Session, client_message_id: str) -> tuple[Message, Message] | None:
        for index, message in enumerate(session.messages):
            if message.client_message_id == client_message_id:
                return message, session.messages[index + 1]
        return None
