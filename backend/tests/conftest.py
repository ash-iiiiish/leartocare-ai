from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.llm.mock_provider import MockProvider
from app.main import create_app
from app.repositories.memory import InMemorySessionRepository
from app.services.persona_registry import PersonaRegistry
from app.services.session_service import SessionService


class FakeClock:
    def __init__(self):
        self.now = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


def make_settings(**overrides) -> Settings:
    """Settings that ignore any local .env file or API key."""
    return Settings(_env_file=None, **{"groq_api_key": None, "llm_provider": "groq",
           "session_store": "memory", "tts_provider": "browser",
           "langsmith_tracing": False, "langsmith_trace_content": False, "langsmith_api_key": None, "support_contacts": "", "trainer_contact": "", **overrides})


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def service(clock) -> SessionService:
    return SessionService(
        InMemorySessionRepository(),
        PersonaRegistry(),
        idle_timeout=timedelta(minutes=60),
        max_sessions=3,
        clock=clock,
    )


@pytest.fixture
def llm() -> MockProvider:
    return MockProvider()


@pytest.fixture
def client(llm) -> TestClient:
    return TestClient(create_app(make_settings(), llm=llm))


@pytest.fixture
def session(client) -> dict:
    return client.post("/api/sessions").json()


@pytest.fixture
def auth(session) -> dict:
    return {"X-Session-Token": session["session_token"]}
