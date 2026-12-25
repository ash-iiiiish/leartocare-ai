"""ASGI middleware: safe handling of unexpected errors, and a request body limit."""

import logging

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.exceptions import error_body

logger = logging.getLogger(__name__)


class UnhandledErrorMiddleware:
    """Turns an unexpected exception into a safe 500 and logs only its type.

    An ``exception_handler(Exception)`` is not enough: Starlette re-raises after
    it, and the server then logs the message, which may hold conversation text.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            logger.error("Unhandled error: %s", type(exc).__name__)
            if not started:
                response = JSONResponse(
                    error_body("internal_error", "Something went wrong."), status_code=500
                )
                await response(scope, receive, send)


class BodySizeLimitMiddleware:
    """Rejects oversized bodies, including chunked ones with no Content-Length."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        buffered: list[Message] = []
        size = 0
        while True:
            message = await receive()
            buffered.append(message)
            if message["type"] != "http.request":
                break
            size += len(message.get("body", b""))
            if size > self.max_bytes:
                response = JSONResponse(
                    error_body("payload_too_large", "Request body is too large."),
                    status_code=413,
                )
                await response(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        async def replay() -> Message:
            return buffered.pop(0) if buffered else await receive()

        await self.app(scope, replay, send)
