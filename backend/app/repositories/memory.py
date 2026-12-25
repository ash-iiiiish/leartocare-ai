from datetime import datetime

from app.models.session import Session
from app.repositories.base import SessionRepository, is_kept


class InMemorySessionRepository(SessionRepository):
    """Stores copies, so callers must save() to persist a change (as with a database)."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def get(self, session_id: str) -> Session | None:
        session = self._sessions.get(session_id)
        return session.model_copy(deep=True) if session else None

    def save(self, session: Session) -> None:
        self._sessions[session.id] = session.model_copy(deep=True)

    def delete(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def delete_expired(self, idle_cutoff: datetime, retention_cutoff: datetime) -> int:
        stale = [
            s.id
            for s in self._sessions.values()
            if s.last_active_at <= (retention_cutoff if is_kept(s) else idle_cutoff)
        ]
        for session_id in stale:
            del self._sessions[session_id]
        return len(stale)

    def count(self) -> int:
        return len(self._sessions)
