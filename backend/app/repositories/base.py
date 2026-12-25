"""Storage interface. Implement this to add SQLite, PostgreSQL or Redis."""

from abc import ABC, abstractmethod
from datetime import datetime

from app.models.session import Session, SessionStatus


def is_kept(session: Session) -> bool:
    """Finished and flagged sessions are kept longer than abandoned ones."""
    return session.status == SessionStatus.ENDED or session.requires_trainer


class SessionRepository(ABC):
    @abstractmethod
    def get(self, session_id: str) -> Session | None: ...

    @abstractmethod
    def save(self, session: Session) -> None: ...

    @abstractmethod
    def delete(self, session_id: str) -> None: ...

    @abstractmethod
    def delete_expired(self, idle_cutoff: datetime, retention_cutoff: datetime) -> int:
        """Delete sessions idle past their limit (see is_kept); return how many."""

    @abstractmethod
    def count(self) -> int: ...
