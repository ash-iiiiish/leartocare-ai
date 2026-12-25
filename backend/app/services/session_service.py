"""Session lifecycle: create, authorise, change status, expire.

Methods are synchronous and never await, so on a single event loop each one
runs to completion without interleaving.
"""

import hashlib
import logging
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.core.exceptions import (
    InvalidTransitionError,
    MessageNotFoundError,
    SessionFlaggedError,
    SessionAuthError,
    SessionCapacityError,
    SessionNotFoundError,
)
from app.models.conversation import Speaker
from app.models.session import ALLOWED_TRANSITIONS, Session, SessionStatus
from app.repositories.base import SessionRepository, is_kept
from app.services import safety_messages
from app.services.persona_registry import PersonaRegistry

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SessionService:
    def __init__(
        self,
        repository: SessionRepository,
        personas: PersonaRegistry,
        idle_timeout: timedelta,
        max_sessions: int,
        clock: Callable[[], datetime] = _utcnow,
        retention: timedelta = timedelta(days=7),
    ):
        self._repo = repository
        self._personas = personas
        self._idle_timeout = idle_timeout
        self._retention = retention
        self._max_sessions = max_sessions
        self._clock = clock

    def create(self, persona_id: str) -> tuple[Session, str]:
        """Return the new session and its token. Only the token's hash is stored."""
        persona = self._personas.get(persona_id)
        self.purge_expired()
        if self._repo.count() >= self._max_sessions:
            raise SessionCapacityError()

        now = self._clock()
        token = secrets.token_urlsafe(32)
        session = Session(
            id=secrets.token_urlsafe(16),
            token_hash=_hash_token(token),
            persona_id=persona.id,
            created_at=now,
            last_active_at=now,
        )
        session.add_message(Speaker.MARGARET, persona.opening_line, now)
        self._repo.save(session)
        logger.info("session_created id=%s", session.id)
        return session, token

    def get(self, session_id: str, token: str | None) -> Session:
        """Load a session for its owner and refresh its idle timer."""
        session = self._repo.get(session_id)
        now = self._clock()
        if session is None:
            raise SessionNotFoundError()
        limit = self._retention if is_kept(session) else self._idle_timeout
        if now - session.last_active_at >= limit:
            self._repo.delete(session_id)
            raise SessionNotFoundError()
        if not token or not secrets.compare_digest(_hash_token(token), session.token_hash):
            raise SessionAuthError()
        session.last_active_at = now
        self._repo.save(session)
        return session

    def pause(self, session_id: str, token: str | None) -> Session:
        session = self.get(session_id, token)
        return self._transition(session, SessionStatus.PAUSED)

    def resume(self, session_id: str, token: str | None) -> Session:
        session = self.get(session_id, token)
        if session.status == SessionStatus.CHECK_IN:
            session.add_message(
                Speaker.SYSTEM, safety_messages.CONTINUED, self._clock(), in_roleplay=False
            )
        return self._transition(session, SessionStatus.ACTIVE)

    def request_support(self, session_id: str, token: str | None) -> Session:
        """The student asked for help. Safe to repeat."""
        session = self.get(session_id, token)
        if session.status == SessionStatus.ESCALATED:
            return session
        session.requires_trainer = True
        session.add_message(
            Speaker.SYSTEM, safety_messages.ASKED_FOR_HELP, self._clock(), in_roleplay=False
        )
        session = self._transition(session, SessionStatus.ESCALATED)
        logger.warning("trainer_attention_required id=%s", session.id)
        return session

    def request_check_in(self, session_id: str, token: str | None) -> Session:
        session = self.get(session_id, token)
        return self._transition(session, SessionStatus.CHECK_IN)

    def escalate(self, session_id: str, token: str | None) -> Session:
        session = self.get(session_id, token)
        session.requires_trainer = True
        return self._transition(session, SessionStatus.ESCALATED)

    def end(self, session_id: str, token: str | None) -> Session:
        session = self.get(session_id, token)
        return self._transition(session, SessionStatus.ENDED)

    def delete(self, session_id: str, token: str | None) -> None:
        session = self.get(session_id, token)
        if session.requires_trainer:
            raise SessionFlaggedError()
        self._repo.delete(session_id)
        logger.info("session_deleted id=%s", session_id)

    def flag_unrealistic(self, session_id: str, token: str | None, message_id: str) -> None:
        session = self.get(session_id, token)
        for message in session.messages:
            if message.id == message_id and message.speaker == Speaker.MARGARET:
                message.flagged_unrealistic = True
                self._repo.save(session)
                return
        raise MessageNotFoundError()

    def save(self, session: Session) -> None:
        self._repo.save(session)

    def purge_expired(self) -> int:
        now = self._clock()
        removed = self._repo.delete_expired(now - self._idle_timeout, now - self._retention)
        if removed:
            logger.info("sessions_expired count=%d", removed)
        return removed

    def _transition(self, session: Session, target: SessionStatus) -> Session:
        if target not in ALLOWED_TRANSITIONS[session.status]:
            raise InvalidTransitionError(
                f"A session that is '{session.status}' cannot become '{target}'."
            )
        session.status = target
        self._repo.save(session)
        logger.info("session_status id=%s status=%s", session.id, target)
        return session
