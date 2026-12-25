"""Groq chat completions over plain HTTPS."""

import asyncio
import logging

import httpx
from pydantic import BaseModel

from app.core import tracing
from app.core.exceptions import LLMBusyError, LLMError, LLMNotConfiguredError, LLMTimeoutError
from app.llm.base import ChatMessage, LLMProvider

logger = logging.getLogger(__name__)

BASE_URL = "https://api.groq.com/openai/v1"
MAX_RATE_LIMIT_WAIT = 8.0  # seconds


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, ValueError):
        return None


class GroqProvider(LLMProvider):
    def __init__(
        self,
        api_key: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._api_key = api_key.strip()
        self._client = httpx.AsyncClient(
            base_url=BASE_URL, timeout=timeout, transport=transport
        )

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        output: type[BaseModel] | None = None,
    ) -> str:
        if not self._api_key:
            raise LLMNotConfiguredError()

        payload: dict = {
            "model": model,
            "messages": [m.model_dump() for m in messages],
            "max_completion_tokens": max_tokens,
            "temperature": temperature,
        }
        if model.startswith("openai/gpt-oss"):
            # Reasoning tokens count against the limit; keep them few and unreturned.
            payload |= {"reasoning_effort": "low", "include_reasoning": False}

        if output:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": output.__name__,
                    "strict": True,
                    "schema": output.model_json_schema(),
                },
            }

        response = await self._post(payload)
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, LookupError, TypeError):
            logger.error("groq_bad_response")
            raise LLMError() from None
        tracing.record_usage(data.get("usage"))
        return content if isinstance(content, str) else ""

    async def _post(self, payload: dict) -> httpx.Response:
        """One retry for connection failures, 5xx and short rate limits."""
        headers = {"Authorization": f"Bearer {self._api_key}"}
        for attempt in (1, 2):
            try:
                response = await self._client.post(
                    "/chat/completions", json=payload, headers=headers
                )
            except httpx.TimeoutException:
                logger.warning("groq_timeout")
                raise LLMTimeoutError() from None
            except httpx.HTTPError as exc:
                logger.warning("groq_network_error type=%s", type(exc).__name__)
                if attempt == 1:
                    continue
                raise LLMError() from None

            status = response.status_code
            if status == 200:
                return response
            # The error body may quote the prompt, so only the status is logged.
            logger.warning("groq_http_error status=%d", status)
            if status in (401, 403):
                raise LLMNotConfiguredError()
            if status == 429:
                wait = _retry_after(response)
                if attempt == 1 and wait is not None and wait <= MAX_RATE_LIMIT_WAIT:
                    await asyncio.sleep(wait)
                    continue
                raise LLMBusyError()
            if status < 500 or attempt == 2:
                raise LLMError()
        raise LLMError()  # pragma: no cover

    async def aclose(self) -> None:
        await self._client.aclose()
