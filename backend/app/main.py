"""Application factory. Run with: uvicorn app.main:create_app --factory"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.middleware import BodySizeLimitMiddleware, UnhandledErrorMiddleware
from app.api.routes import health, sessions
from app.core import tracing
from app.core.config import BACKEND_DIR, Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimiter
from app.llm.base import LLMProvider
from app.llm.factory import build_provider
from app.llm.groq_speech import GroqSpeech
from app.llm.traced_provider import TracedProvider
from app.repositories.base import SessionRepository
from app.repositories.memory import InMemorySessionRepository
from app.repositories.sqlite import SqliteSessionRepository
from app.services.character_service import CharacterService
from app.services.communication_analyzer import CommunicationAnalyzer
from app.services.conversation_service import ConversationService
from app.services.feedback_service import FeedbackService
from app.services.memory_service import MemoryService
from app.services.persona_registry import PersonaRegistry
from app.services.safety_service import SafetyService
from app.services.session_service import SessionService
from app.services.speech_service import SpeechService


FRONTEND_DIR = BACKEND_DIR.parent / "frontend"


def build_repository(settings: Settings) -> SessionRepository:
    if settings.session_store == "memory":
        return InMemorySessionRepository()
    return SqliteSessionRepository(BACKEND_DIR / settings.sqlite_path)


def build_speech(settings: Settings) -> GroqSpeech | None:
    if settings.tts_provider != "groq" or settings.llm_provider != "groq":
        return None
    if not settings.llm_configured:
        return None
    return GroqSpeech(
        settings.groq_api_key.get_secret_value(),
        model=settings.groq_tts_model,
        voice=settings.tts_voice,
        direction=settings.tts_direction,
        timeout=settings.llm_timeout_seconds,
    )


def create_app(
    settings: Settings | None = None,
    repository: SessionRepository | None = None,
    llm: LLMProvider | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    tracing.configure(settings)
    llm = TracedProvider(llm or build_provider(settings), settings.llm_provider)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await llm.aclose()
        await app.state.speech_service.aclose()
        tracing.flush()

    app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
    personas = PersonaRegistry()
    app.state.settings = settings
    app.state.personas = personas
    app.state.rate_limiter = RateLimiter()
    app.state.session_service = SessionService(
        repository=repository or build_repository(settings),
        personas=personas,
        idle_timeout=timedelta(minutes=settings.session_idle_timeout_minutes),
        max_sessions=settings.max_sessions,
        retention=timedelta(days=settings.history_retention_days),
    )
    app.state.conversation_service = ConversationService(
        sessions=app.state.session_service,
        personas=personas,
        safety=SafetyService(llm, model=settings.groq_analysis_model),
        analyzer=CommunicationAnalyzer(llm, model=settings.groq_analysis_model),
        character=CharacterService(llm, model=settings.groq_character_model),
        memory=MemoryService(
            llm, model=settings.groq_analysis_model, window=settings.history_window
        ),
        max_student_turns=settings.max_student_turns,
    )

    app.state.feedback_service = FeedbackService(
        llm,
        model=settings.groq_character_model,
        sessions=app.state.session_service,
        conversation=app.state.conversation_service,
    )

    app.state.speech_service = SpeechService(
        app.state.session_service, build_speech(settings)
    )

    if not settings.support_contacts:
        logging.getLogger(__name__).warning("SUPPORT_CONTACTS is not set")

    register_exception_handlers(app)
    # The last middleware added is outermost, so CORS headers also reach 413 and 500 responses.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Session-Token"],
    )
    app.include_router(health.router, prefix="/api")
    app.include_router(sessions.router, prefix="/api")
    if settings.serve_frontend and FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app
