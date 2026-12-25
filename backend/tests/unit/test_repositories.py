from datetime import timedelta

import pytest

from app.core.exceptions import SessionNotFoundError
from app.repositories.memory import InMemorySessionRepository
from app.repositories.sqlite import SqliteSessionRepository
from app.services.persona_registry import PersonaRegistry
from app.services.session_service import SessionService


@pytest.fixture(params=["memory", "sqlite"])
def repo(request, tmp_path):
    if request.param == "memory":
        return InMemorySessionRepository()
    return SqliteSessionRepository(tmp_path / "s.db")


def make(repo, clock):
    return SessionService(
        repo, PersonaRegistry(), timedelta(minutes=60), 10, clock, retention=timedelta(days=7)
    )


def test_round_trip_and_retention(repo, clock):
    service = make(repo, clock)
    open_, open_token = service.create("margaret")
    done, done_token = service.create("margaret")
    service.end(done.id, done_token)
    clock.advance(hours=2)
    assert service.purge_expired() == 1
    assert service.get(done.id, done_token).messages[0].speaker == "margaret"
    with pytest.raises(SessionNotFoundError):
        service.get(open_.id, open_token)
    clock.advance(days=7)
    assert service.purge_expired() == 1
    assert repo.count() == 0


def test_sqlite_survives_restart(tmp_path, clock):
    path = tmp_path / "s.db"
    session, token = make(SqliteSessionRepository(path), clock).create("margaret")
    assert make(SqliteSessionRepository(path), clock).get(session.id, token).id == session.id
