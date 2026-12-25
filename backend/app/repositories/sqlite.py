"""Local persistence. Transcripts are stored unencrypted: protect the file."""

import sqlite3
from datetime import datetime
from pathlib import Path

from app.models.session import Session
from app.repositories.base import SessionRepository, is_kept


class SqliteSessionRepository(SessionRepository):
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        # Only the event loop thread uses the connection while serving.
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS sessions ("
            "id TEXT PRIMARY KEY, last_active REAL NOT NULL, kept INTEGER NOT NULL, "
            "data TEXT NOT NULL)"
        )

    def get(self, session_id: str) -> Session | None:
        row = self._db.execute(
            "SELECT data FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        return Session.model_validate_json(row[0]) if row else None

    def save(self, session: Session) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO sessions VALUES (?, ?, ?, ?)",
            (
                session.id,
                session.last_active_at.timestamp(),
                int(is_kept(session)),
                session.model_dump_json(),
            ),
        )

    def delete(self, session_id: str) -> None:
        self._db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))

    def delete_expired(self, idle_cutoff: datetime, retention_cutoff: datetime) -> int:
        cursor = self._db.execute(
            "DELETE FROM sessions WHERE (kept = 0 AND last_active <= ?) "
            "OR (kept = 1 AND last_active <= ?)",
            (idle_cutoff.timestamp(), retention_cutoff.timestamp()),
        )
        return cursor.rowcount

    def count(self) -> int:
        return self._db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
