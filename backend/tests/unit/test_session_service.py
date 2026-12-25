import pytest

from app.core.exceptions import (
    InvalidTransitionError,
    SessionAuthError,
    SessionCapacityError,
    SessionNotFoundError,
    UnknownPersonaError,
)
from app.models.conversation import Speaker
from app.models.session import SessionStatus


def test_new_session_opens_with_margaret(service):
    session, token = service.create("margaret")
    assert session.status == SessionStatus.ACTIVE
    assert [m.speaker for m in session.messages] == [Speaker.MARGARET]
    assert token not in session.model_dump_json()


def test_pause_and_resume(service):
    session, token = service.create("margaret")
    assert service.pause(session.id, token).status == SessionStatus.PAUSED
    assert service.resume(session.id, token).status == SessionStatus.ACTIVE


def test_check_in_can_resume(service):
    session, token = service.create("margaret")
    service.request_check_in(session.id, token)
    assert service.resume(session.id, token).status == SessionStatus.ACTIVE


def test_escalated_session_can_only_end(service):
    session, token = service.create("margaret")
    escalated = service.escalate(session.id, token)
    assert escalated.requires_trainer
    for action in (service.resume, service.pause, service.request_check_in):
        with pytest.raises(InvalidTransitionError):
            action(session.id, token)
    ended = service.end(session.id, token)
    assert ended.status == SessionStatus.ENDED
    assert ended.requires_trainer


def test_ended_session_is_final(service):
    session, token = service.create("margaret")
    service.end(session.id, token)
    with pytest.raises(InvalidTransitionError):
        service.resume(session.id, token)


def test_token_from_another_session_is_rejected(service):
    first, _ = service.create("margaret")
    _, other_token = service.create("margaret")
    for token in (other_token, None, "", "wrong"):
        with pytest.raises(SessionAuthError):
            service.get(first.id, token)


def test_idle_session_expires(service, clock):
    session, token = service.create("margaret")
    clock.advance(minutes=59)
    service.get(session.id, token)  # activity restarts the timer
    clock.advance(minutes=59)
    service.get(session.id, token)
    clock.advance(minutes=60)
    with pytest.raises(SessionNotFoundError):
        service.get(session.id, token)


def test_capacity_is_freed_by_expiry(service, clock):
    for _ in range(3):
        service.create("margaret")
    with pytest.raises(SessionCapacityError):
        service.create("margaret")
    clock.advance(hours=2)
    service.create("margaret")


def test_unknown_persona(service):
    with pytest.raises(UnknownPersonaError):
        service.create("nobody")
