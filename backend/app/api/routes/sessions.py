"""Thin HTTP layer. Business rules live in the services.

Handlers are ``async def`` on purpose: they run on the event loop, which keeps
the in-memory stores free of thread races.
"""

from fastapi import APIRouter, Depends, Response

from app.api.deps import (
    ConversationDep,
    FeedbackDep,
    PersonasDep,
    SettingsDep,
    SessionServiceDep,
    SessionToken,
    SpeechDep,
    rate_limit,
    rate_limit_session_create,
)
from app.schemas.requests import CreateSessionRequest, SendMessageRequest
from app.schemas.responses import (
    EndedOut,
    MessageOut,
    PersonaOut,
    ReplyOut,
    SessionCreatedOut,
    SessionDetailOut,
    SessionOut,
    SupportRequestedOut,
)
from app.models.conversation import Speaker
from app.services.safety_messages import support_info

router = APIRouter(prefix="/sessions", tags=["sessions"], dependencies=[Depends(rate_limit)])


@router.post(
    "",
    status_code=201,
    response_model=SessionCreatedOut,
    dependencies=[Depends(rate_limit_session_create)],
)
async def create_session(
    service: SessionServiceDep,
    personas: PersonasDep,
    settings: SettingsDep,
    speech: SpeechDep,
    body: CreateSessionRequest | None = None,
) -> SessionCreatedOut:
    request = body or CreateSessionRequest()
    session, token = service.create(request.persona_id)
    return SessionCreatedOut(
        **SessionOut.fields_from(session),
        session_token=token,
        server_voice=speech.available,
        persona=PersonaOut.from_model(personas.get(session.persona_id)),
        message=MessageOut.from_model(session.messages[0]),
        support=support_info(settings),
    )


@router.get("/{session_id}", response_model=SessionDetailOut)
async def get_session(
    session_id: str,
    service: SessionServiceDep,
    personas: PersonasDep,
    settings: SettingsDep,
    speech: SpeechDep,
    token: SessionToken = None,
) -> SessionDetailOut:
    session = service.get(session_id, token)
    return SessionDetailOut(
        **SessionOut.fields_from(session),
        persona=PersonaOut.from_model(personas.get(session.persona_id)),
        messages=[MessageOut.from_model(m) for m in session.messages],
        support=support_info(settings),
        assessment=session.assessment,
        server_voice=speech.available,
    )


@router.post("/{session_id}/messages", response_model=ReplyOut)
async def send_message(
    session_id: str,
    body: SendMessageRequest,
    conversation: ConversationDep,
    settings: SettingsDep,
    token: SessionToken = None,
) -> ReplyOut:
    session, student, reply = await conversation.send_message(
        session_id, token, body.text, body.input_mode, body.client_message_id
    )
    return ReplyOut(
        **SessionOut.fields_from(session),
        student_message=MessageOut.from_model(student),
        message=MessageOut.from_model(reply),
        # A system reply means the safety service stepped in.
        support=support_info(settings) if reply.speaker == Speaker.SYSTEM else None,
        speak=reply.speaker == Speaker.MARGARET,
    )


@router.post("/{session_id}/support", response_model=SupportRequestedOut)
async def request_support(
    session_id: str,
    service: SessionServiceDep,
    settings: SettingsDep,
    token: SessionToken = None,
) -> SupportRequestedOut:
    session = service.request_support(session_id, token)
    note = next(m for m in reversed(session.messages) if m.speaker == Speaker.SYSTEM)
    return SupportRequestedOut(
        **SessionOut.fields_from(session),
        message=MessageOut.from_model(note),
        support=support_info(settings),
    )


@router.post("/{session_id}/pause", response_model=SessionOut)
async def pause_session(
    session_id: str, service: SessionServiceDep, token: SessionToken = None
) -> SessionOut:
    return SessionOut.from_model(service.pause(session_id, token))


@router.post("/{session_id}/resume", response_model=SessionOut)
async def resume_session(
    session_id: str, service: SessionServiceDep, token: SessionToken = None
) -> SessionOut:
    return SessionOut.from_model(service.resume(session_id, token))


@router.post("/{session_id}/end", response_model=EndedOut)
async def end_session(
    session_id: str, feedback: FeedbackDep, token: SessionToken = None
) -> EndedOut:
    session = await feedback.end(session_id, token)
    return EndedOut(
        **SessionOut.fields_from(session),
        assessment=session.assessment,
        messages=[MessageOut.from_model(m) for m in session.messages],
    )


@router.post("/{session_id}/messages/{message_id}/flag", status_code=204)
async def flag_message(
    session_id: str, message_id: str, service: SessionServiceDep, token: SessionToken = None
) -> None:
    service.flag_unrealistic(session_id, token, message_id)


@router.delete("/{session_id}", status_code=204)
async def delete_session(
    session_id: str, service: SessionServiceDep, token: SessionToken = None
) -> None:
    service.delete(session_id, token)


@router.get("/{session_id}/messages/{message_id}/audio")
async def message_audio(
    session_id: str, message_id: str, speech: SpeechDep, token: SessionToken = None
) -> Response:
    audio = await speech.audio(session_id, token, message_id)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
