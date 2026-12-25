"""The Groq adapter against a fake transport: no network, no key."""

import asyncio
import json

import httpx
import pytest

from app.core.exceptions import LLMBusyError, LLMError, LLMNotConfiguredError, LLMTimeoutError
from app.llm.base import ChatMessage
from app.llm.groq_provider import GroqProvider
from app.schemas.llm_outputs import TurnAnalysis

MESSAGES = [ChatMessage(role="user", content="hello")]


def complete(handler, key="test-key", model="openai/gpt-oss-120b"):
    provider = GroqProvider(key, timeout=1, transport=httpx.MockTransport(handler))
    return asyncio.run(
        provider.complete(MESSAGES, model=model, max_tokens=50, temperature=0.5)
    )


def ok(content="Hello dear"):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_request_shape():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content), auth=request.headers["authorization"])
        return ok()

    assert complete(handler) == "Hello dear"
    assert seen["auth"] == "Bearer test-key"
    assert seen["reasoning_effort"] == "low" and seen["include_reasoning"] is False
    assert seen["max_completion_tokens"] == 50
    assert "tools" not in seen


@pytest.mark.parametrize(
    "status,error", [(401, LLMNotConfiguredError), (429, LLMBusyError), (400, LLMError)]
)
def test_http_errors(status, error):
    with pytest.raises(error):
        complete(lambda _: httpx.Response(status, json={}))


def test_server_error_is_retried_once():
    responses = [httpx.Response(500), ok("Second time")]
    assert complete(lambda _: responses.pop(0)) == "Second time"


def test_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMTimeoutError):
        complete(handler)


def test_malformed_response():
    with pytest.raises(LLMError):
        complete(lambda _: httpx.Response(200, json={"choices": []}))


def test_null_content_becomes_empty():
    assert complete(lambda _: ok(None)) == ""


def test_no_key_makes_no_request():
    with pytest.raises(LLMNotConfiguredError):
        complete(lambda _: pytest.fail("request sent"), key="")


def test_structured_output_request():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return ok("{}")

    provider = GroqProvider("k", timeout=1, transport=httpx.MockTransport(handler))
    asyncio.run(
        provider.complete(
            MESSAGES, model="m", max_tokens=5, temperature=0, output=TurnAnalysis
        )
    )
    format_ = seen["response_format"]["json_schema"]
    assert format_["strict"] is True and "pressure" in format_["schema"]["properties"]


def test_short_rate_limit_is_retried():
    responses = [httpx.Response(429, headers={"retry-after": "0"}), ok("Later")]
    assert complete(lambda _: responses.pop(0)) == "Later"


def test_long_rate_limit_is_not_waited_for():
    with pytest.raises(LLMBusyError):
        complete(lambda _: httpx.Response(429, headers={"retry-after": "60"}))
