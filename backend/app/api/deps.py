"""Dependency injection: routes receive services built once in create_app()."""

from typing import Annotated

from fastapi import Depends, Header, Request

from app.core.config import Settings
from app.services.conversation_service import ConversationService
from app.services.feedback_service import FeedbackService
from app.services.speech_service import SpeechService
from app.services.persona_registry import PersonaRegistry
from app.services.session_service import SessionService


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_session_service(request: Request) -> SessionService:
    return request.app.state.session_service


def get_conversation_service(request: Request) -> ConversationService:
    return request.app.state.conversation_service


def get_feedback_service(request: Request) -> FeedbackService:
    return request.app.state.feedback_service


def get_speech_service(request: Request) -> SpeechService:
    return request.app.state.speech_service


def get_persona_registry(request: Request) -> PersonaRegistry:
    return request.app.state.personas


def _client_ip(request: Request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers and --forwarded-allow-ips.
    return request.client.host if request.client else "unknown"


async def rate_limit(request: Request) -> None:
    limit = request.app.state.settings.rate_limit_per_minute
    request.app.state.rate_limiter.check(f"api:{_client_ip(request)}", limit)


async def rate_limit_session_create(request: Request) -> None:
    limit = request.app.state.settings.session_create_limit_per_minute
    request.app.state.rate_limiter.check(f"create:{_client_ip(request)}", limit)


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
SessionServiceDep = Annotated[SessionService, Depends(get_session_service)]
ConversationDep = Annotated[ConversationService, Depends(get_conversation_service)]
FeedbackDep = Annotated[FeedbackService, Depends(get_feedback_service)]
SpeechDep = Annotated[SpeechService, Depends(get_speech_service)]
PersonasDep = Annotated[PersonaRegistry, Depends(get_persona_registry)]
SessionToken = Annotated[str | None, Header(alias="X-Session-Token", max_length=128)]
