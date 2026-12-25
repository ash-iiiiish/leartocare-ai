import asyncio
import io
import wave

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import LLMBusyError
from app.llm.groq_speech import GroqSpeech, split_text
from app.main import create_app
from tests.conftest import make_settings


def wav(frames=4):
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(8000)
        f.writeframes(b"\0\0" * frames)
    return out.getvalue()


def make(handler):
    return GroqSpeech("key", "model", "diana", "softly", 5, httpx.MockTransport(handler))


@pytest.fixture
def setup(llm):
    sent = []

    def handler(request):
        sent.append(request.content.decode())
        return httpx.Response(200, content=wav())

    app = create_app(make_settings(), llm=llm)
    app.state.speech_service._speech = make(handler)
    client = TestClient(app)
    session = client.post("/api/sessions").json()
    url = f"/api/sessions/{session['session_id']}/messages"
    return client, session, url, {"X-Session-Token": session["session_token"]}, sent


def test_margaret_line_is_spoken_softly_and_cached(setup):
    client, session, url, auth, sent = setup
    assert session["server_voice"] is True
    for _ in range(2):
        response = client.get(f"{url}/m1/audio", headers=auth)
        assert response.status_code == 200 and response.content.startswith(b"RIFF")
    assert len(sent) == 1 and "[softly] Oh dear" in sent[0] and '"diana"' in sent[0]


def test_only_margaret_lines_with_the_token(setup):
    client, _, url, auth, sent = setup
    body = {"text": "Hello", "client_message_id": "message-0001"}
    student = client.post(url, json=body, headers=auth).json()["student_message"]["id"]
    assert client.get(f"{url}/{student}/audio", headers=auth).status_code == 404
    assert client.get(f"{url}/m1/audio").status_code in (401, 403, 404)
    assert sent == []


def test_off_in_browser_mode(client, session, auth):
    assert session["server_voice"] is False
    url = f"/api/sessions/{session['session_id']}/messages/m1/audio"
    assert client.get(url, headers=auth).status_code == 503


def test_long_lines_are_split_and_joined():
    text = "I am rather cold today, dear, and I would like to sit a while. " * 6
    assert all(len(p) <= 190 for p in split_text(text, 190))
    assert " ".join(split_text(text, 190)) == text.strip()
    audio, requests = run(make(lambda _: httpx.Response(200, content=wav(4))).synthesize(text))
    with wave.open(io.BytesIO(audio)) as joined:
        assert requests > 1 and joined.getnframes() == 4 * requests


def test_rate_limit_is_reported():
    with pytest.raises(LLMBusyError):
        run(make(lambda _: httpx.Response(429)).synthesize("Hello"))


def run(coroutine):
    return asyncio.run(coroutine)
