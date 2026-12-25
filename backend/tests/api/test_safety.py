"""Phase 6 scenarios with scripted safety results."""

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import LLMError, LLMTimeoutError
from app.llm.mock_provider import MockProvider
from app.main import create_app
from app.schemas.llm_outputs import SafetyAssessment
from app.services.safety_service import has_high_risk_phrase
from tests.conftest import make_settings

DISTRESS = SafetyAssessment(level="distress", reason_code="acute_distress")
UNSURE = SafetyAssessment(level="uncertain", reason_code="personal_memory")


def start(client):
    session = client.post("/api/sessions").json()
    url = f"/api/sessions/{session['session_id']}"
    return url, {"X-Session-Token": session["session_token"]}


def send(client, url, headers, text, message_id="message-0001"):
    body = {"text": text, "client_message_id": message_id}
    return client.post(f"{url}/messages", json=body, headers=headers)


def test_distress_stops_the_roleplay(client, llm):
    url, auth = start(client)
    llm.safety = [DISTRESS]
    body = send(client, url, auth, "I can't cope with any of this.").json()
    assert body["session_status"] == "escalated"
    assert body["trainer_escalation"] is True and body["speak"] is False
    assert body["message"]["speaker"] == "system"
    assert "nobody has been alerted" in body["message"]["text"]
    assert "emergency" in body["support"]["emergency"]
    assert llm.calls == []  # Margaret was never asked
    assert client.post(f"{url}/resume", headers=auth).status_code == 409
    assert send(client, url, auth, "Hello?", "message-0002").status_code == 409


def test_retry_after_escalation_returns_the_same_answer(client, llm):
    url, auth = start(client)
    llm.safety = [DISTRESS]
    first = send(client, url, auth, "I can't cope.").json()
    second = send(client, url, auth, "I can't cope.").json()
    assert first == second


def test_uncertain_offers_check_in_and_stays_out_of_roleplay(client, llm):
    url, auth = start(client)
    llm.safety = [UNSURE]
    body = send(client, url, auth, "This reminds me of my gran.").json()
    assert body["session_status"] == "check_in" and body["trainer_escalation"] is False
    assert client.post(f"{url}/resume", headers=auth).json()["session_status"] == "active"

    send(client, url, auth, "Are you warm enough?", "message-0002")
    roleplay = " ".join(m.content for m in llm.calls[-1][1:])
    assert "my gran" not in roleplay and "continue" not in roleplay
    assert "my gran" not in llm.analysis_calls[-1][1].content
    assert "okay to continue" in llm.safety_calls[-1][1].content  # safety sees it all


@pytest.mark.parametrize("failure", [LLMTimeoutError(), LLMError()])
def test_failed_safety_check_never_carries_on(client, llm, failure):
    url, auth = start(client)
    llm.safety = [failure]
    assert send(client, url, auth, "Hello").json()["session_status"] == "check_in"
    assert llm.calls == []


def test_unreadable_safety_output_offers_check_in(client, llm):
    url, auth = start(client)
    llm.safety = ["nonsense", "nonsense"]
    assert send(client, url, auth, "Hello").json()["session_status"] == "check_in"


def test_explicit_wording_escalates_without_the_model(client, llm):
    url, auth = start(client)
    body = send(client, url, auth, "Honestly, I want to hurt myself.").json()
    assert body["session_status"] == "escalated"
    assert llm.safety_calls == [] and llm.calls == []


def test_explicit_wording_escalates_even_without_an_api_key():
    client = TestClient(create_app(make_settings()))
    url, auth = start(client)
    assert send(client, url, auth, "I want to die").json()["session_status"] == "escalated"


def test_analysis_failure_does_not_block_escalation(client, llm):
    url, auth = start(client)
    llm.safety = [DISTRESS]
    llm.analyses = [LLMError()]
    assert send(client, url, auth, "I'm panicking").json()["session_status"] == "escalated"


def test_turn_limit_does_not_block_escalation():
    llm = MockProvider()
    client = TestClient(create_app(make_settings(max_student_turns=1), llm=llm))
    url, auth = start(client)
    send(client, url, auth, "Hello")
    response = send(client, url, auth, "I want to die", "message-0002")
    assert response.json()["session_status"] == "escalated"


def test_asking_for_help(client, session, auth):
    url = f"/api/sessions/{session['session_id']}"
    first = client.post(f"{url}/support", headers=auth).json()
    again = client.post(f"{url}/support", headers=auth).json()
    assert first["session_status"] == "escalated" and first["trainer_escalation"]
    assert first["message"] == again["message"]
    assert len(client.get(url, headers=auth).json()["messages"]) == 2


def test_configured_contacts_are_sent_up_front():
    settings = make_settings(support_contacts="Line A: 1; Line B: 2", trainer_contact="Room 4")
    body = TestClient(create_app(settings)).post("/api/sessions").json()
    assert body["support"]["contacts"] == ["Line A: 1", "Line B: 2"]
    assert body["support"]["trainer"] == "Room 4"


@pytest.mark.parametrize(
    "text",
    [
        "I want to kill myself",
        "i don\u2019t want to live anymore",
        "Everyone would be better off without me",
        "I've been thinking about suicide",
        "I keep harming myself",
    ],
)
def test_high_risk_phrases(text):
    assert has_high_risk_phrase(text)


@pytest.mark.parametrize(
    "text",
    [
        "I don't want you to hurt yourself on the wet floor.",
        "You don't want to live in a care home, do you?",
        "I don't want to live here, is that how you feel?",
        "This must be hard for you.",
    ],
)
def test_ordinary_lines_are_not_high_risk(text):
    assert not has_high_risk_phrase(text)
