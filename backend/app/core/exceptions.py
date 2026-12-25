"""Domain errors and their mapping to safe JSON responses.

Every error response has the shape ``{"error": {"code": ..., "message": ...}}``.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    status_code = 500
    code = "internal_error"
    message = "Something went wrong."

    def __init__(self, message: str | None = None):
        self.message = message or type(self).message
        super().__init__(self.message)


class SessionNotFoundError(AppError):
    status_code = 404
    code = "session_not_found"
    message = "This session does not exist or has expired."


class SessionAuthError(AppError):
    status_code = 401
    code = "invalid_session_token"
    message = "A valid session token is required."


class InvalidTransitionError(AppError):
    status_code = 409
    code = "invalid_session_state"
    message = "That action is not allowed in the session's current state."


class UnknownPersonaError(AppError):
    status_code = 422
    code = "unknown_persona"
    message = "Unknown persona."


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"
    message = "Too many requests. Please wait a moment and try again."

    def __init__(self, retry_after: int = 60):
        super().__init__()
        self.retry_after = retry_after


class SessionCapacityError(AppError):
    status_code = 503
    code = "server_busy"
    message = "The simulator is at capacity. Please try again shortly."


class DuplicateMessageError(AppError):
    status_code = 409
    code = "duplicate_message_id"
    message = "That message id was already used for different text."


class TurnLimitError(AppError):
    status_code = 409
    code = "turn_limit_reached"
    message = "This session has reached its message limit. Please end it."


class MessageNotFoundError(AppError):
    status_code = 404
    code = "message_not_found"
    message = "That message does not exist."


class VoiceUnavailableError(AppError):
    status_code = 503
    code = "voice_unavailable"
    message = "The natural voice isn't available."


class SessionFlaggedError(AppError):
    status_code = 409
    code = "session_flagged"
    message = "This session is marked for your trainer, so it is kept for now."


class LLMError(AppError):
    status_code = 502
    code = "llm_error"
    message = "Margaret could not reply just now. Please try again."


class LLMTimeoutError(LLMError):
    status_code = 504
    code = "llm_timeout"
    message = "The reply took too long. Please try again."


class LLMBusyError(LLMError):
    status_code = 503
    code = "llm_busy"
    message = "The AI service is busy. Please wait a moment and try again."


class LLMNotConfiguredError(LLMError):
    status_code = 503
    code = "llm_not_configured"
    message = "The AI service is not set up correctly. Please contact your trainer."


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = None
        if isinstance(exc, RateLimitedError):
            headers = {"Retry-After": str(exc.retry_after)}
        return JSONResponse(
            error_body(exc.code, exc.message), status_code=exc.status_code, headers=headers
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default response echoes the submitted input. Report only field names.
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        return JSONResponse(
            error_body("invalid_request", f"Invalid value for: {', '.join(fields)}"),
            status_code=422,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            error_body("http_error", str(exc.detail)),
            status_code=exc.status_code,
            headers=exc.headers,
        )
