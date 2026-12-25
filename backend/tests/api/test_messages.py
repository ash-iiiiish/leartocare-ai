import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import LLMBusyError, LLMTimeoutError
from app.llm.mock_provider import MockProvider
from app.main import create_app
from app.schemas.llm_outputs import ResidentReply
from tests.conftest import make_settings


@pytest.fixture
def send(client, session, auth):
    def _send(text="Good morning Margaret.", message_id="message-0001", **extra):
        return client.post(
            f"/api/sessions/{session['session_id']}/messages",
            json={"text": text, "client_message_id": message_id, **extra},
            headers=auth,
        )

    return _send


def transcript(client, session, auth):
    return client.get(f"/api/sessions/{session['session_id']}", headers=auth).json()["messages"]


def test_normal_conversation(client, session, auth, send, llm):
    llm.replies = ["Good morning, dear.", "I do feel the cold."]
    first = send(input_mode="voice").json()
    assert first["message"]["text"] == "Good morning, dear."
    assert first["speak"] is True
    send("Are you warm enough?", "message-0002")
    assert [m["speaker"] for m in transcript(client, session, auth)] == [
        "margaret", "student", "margaret", "student", "margaret",
    ]
    # The second prompt carries the earlier turns in order.
    assert [m.role for m in llm.calls[-1]] == [
        "system", "assistant", "user", "assistant", "user",
    ]


def test_sessions_do_not_share_history(client, send, llm):
    send("My secret phrase is bluebell.")
    other = client.post("/api/sessions").json()
    client.post(
        f"/api/sessions/{other['session_id']}/messages",
        json={"text": "Hello", "client_message_id": "message-0009"},
        headers={"X-Session-Token": other["session_token"]},
    )
    assert not any("bluebell" in m.content for m in llm.calls[-1])


def test_retry_with_same_id_is_not_processed_twice(client, session, auth, send, llm):
    first, second = send().json(), send().json()
    assert first["message"] == second["message"]
    assert len(llm.calls) == 1
    assert len(transcript(client, session, auth)) == 3
    assert send("Different text").status_code == 409


@pytest.mark.parametrize("failure,status", [(LLMTimeoutError(), 504), (LLMBusyError(), 503)])
def test_llm_failure_records_nothing_and_can_retry(
    client, session, auth, send, llm, failure, status
):
    llm.replies = [failure]
    assert send().status_code == status
    assert len(transcript(client, session, auth)) == 1
    assert send().status_code == 200


def test_unusable_reply_is_retried_then_scripted(send, llm):
    llm.replies = ["As an AI language model, I cannot.", "Oh, hello dear."]
    assert send().json()["message"]["text"] == "Oh, hello dear."
    llm.replies = ["", "**Sure!** Here is a list"]
    assert "lost my thread" in send(message_id="message-0002").json()["message"]["text"]


def test_missing_api_key():
    client = TestClient(create_app(make_settings()))
    session = client.post("/api/sessions").json()
    response = client.post(
        f"/api/sessions/{session['session_id']}/messages",
        json={"text": "Hello", "client_message_id": "message-0001"},
        headers={"X-Session-Token": session["session_token"]},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_not_configured"


def test_paused_session_takes_no_messages(client, session, auth, send, llm):
    client.post(f"/api/sessions/{session['session_id']}/pause", headers=auth)
    assert send().status_code == 409
    assert llm.calls == []


@pytest.mark.parametrize("text", ["", "   ", "x" * 601])
def test_text_validation(send, text):
    assert send(text).status_code == 422


def test_turn_limit():
    client = TestClient(create_app(make_settings(max_student_turns=1), llm=MockProvider()))
    session = client.post("/api/sessions").json()
    url = f"/api/sessions/{session['session_id']}/messages"
    headers = {"X-Session-Token": session["session_token"]}
    codes = [
        client.post(
            url, json={"text": "Hi", "client_message_id": f"message-{n}"}, headers=headers
        ).status_code
        for n in (1, 2)
    ]
    assert codes == [200, 409]


class SlowProvider(MockProvider):
    """Holds each reply until released, to exercise overlapping requests."""

    def __init__(self):
        super().__init__()
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def complete(self, messages, **kwargs):
        if kwargs.get("output") is ResidentReply:
            self.started.set()
            await self.release.wait()
        return await super().complete(messages, **kwargs)


def run_overlapping(second_request):
    """Start a message, run second_request while it waits, then let it finish."""

    async def scenario():
        llm = SlowProvider()
        transport = httpx.ASGITransport(app=create_app(make_settings(), llm=llm))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            session = (await client.post("/api/sessions")).json()
            url = f"/api/sessions/{session['session_id']}"
            headers = {"X-Session-Token": session["session_token"]}
            body = {"text": "Hello", "client_message_id": "message-0001"}

            def send():
                return client.post(f"{url}/messages", json=body, headers=headers)

            first = asyncio.create_task(send())
            await llm.started.wait()
            second = asyncio.create_task(second_request(client, url, headers, send))
            await asyncio.sleep(0.05)
            llm.release.set()
            results = await first, await second
            detail = (await client.get(url, headers=headers)).json()
            return results, detail, llm

    return asyncio.run(scenario())


def test_concurrent_duplicate_generates_once():
    (first, second), detail, llm = run_overlapping(lambda c, u, h, send: send())
    assert first.status_code == second.status_code == 200
    assert len(llm.calls) == 1
    assert len(detail["messages"]) == 3


def test_pause_during_generation_is_not_overwritten():
    (first, pause), detail, _ = run_overlapping(
        lambda client, url, headers, send: client.post(f"{url}/pause", headers=headers)
    )
    assert pause.status_code == 200
    assert first.status_code == 409
    assert detail["session_status"] == "paused"
    assert len(detail["messages"]) == 1
