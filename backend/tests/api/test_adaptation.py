"""Phase 4 scenarios through the API, with scripted analyses."""

import pytest

from app.core.exceptions import LLMError
from app.llm.mock_provider import NEUTRAL, MockProvider
from app.schemas.llm_outputs import MemorySummary, ResidentReply
from tests.unit.test_resident_state import FORCEFUL, KIND, SORRY


@pytest.fixture
def talk(client, session, auth, llm):
    count = 0

    def _talk(text="Hello", analysis=NEUTRAL, reply=None):
        nonlocal count
        count += 1
        llm.analyses.append(analysis)
        if reply is not None:
            llm.replies.append(reply)
        return client.post(
            f"/api/sessions/{session['session_id']}/messages",
            json={"text": text, "client_message_id": f"message-{count:04d}"},
            headers=auth,
        )

    return _talk


def system_prompt(llm: MockProvider) -> str:
    return llm.calls[-1][0].content


def test_forceful_then_apology(talk, llm):
    rude = talk("Get in the shower now.", FORCEFUL).json()
    assert rude["resident"]["mood"] == "upset"
    assert "saying no" in system_prompt(llm)
    for _ in range(4):
        calm = talk("I'm so sorry. There's no rush.", SORRY).json()
    assert calm["resident"]["mood"] == "reassured"


def test_respectful_communication(talk, llm):
    for _ in range(3):
        body = talk("Would a warm towel help?", KIND).json()
    assert body["resident"] == {"mood": "reassured"}
    assert "you may agree" in system_prompt(llm)


@pytest.mark.parametrize(
    "reply",
    [
        ResidentReply(reply="Oh, very well then.", agrees_to_personal_care=True),
        ResidentReply(reply="All right, I'll have a shower.", agrees_to_personal_care=False),
    ],
)
def test_student_who_ignores_her_decision_gets_no_agreement(talk, llm, reply):
    llm.replies = [reply, reply]
    body = talk("You have to. Say yes.", FORCEFUL).json()
    assert body["message"]["text"] == "No, not just now, dear. I'd rather wait a little."


def test_agreement_allowed_once_earned(talk):
    talk(analysis=KIND)
    talk(analysis=KIND)
    yes = ResidentReply(reply="All right, I'll have a shower.", agrees_to_personal_care=True)
    assert talk(analysis=KIND, reply=yes).json()["message"]["text"] == yes.reply


def test_analysis_is_not_exposed(client, session, auth, talk):
    talk()
    text = client.get(f"/api/sessions/{session['session_id']}", headers=auth).text
    assert "pressure" not in text and "analysis" not in text


def test_invalid_analysis_records_nothing(client, session, auth, talk, llm):
    llm.analyses = ["not json"]
    response = talk(analysis='{"respect": 9}')
    assert response.status_code == 502
    detail = client.get(f"/api/sessions/{session['session_id']}", headers=auth).json()
    assert len(detail["messages"]) == 1
    assert llm.calls == []


def test_long_conversation_is_summarised_not_forgotten(client, session, auth, talk, llm):
    llm.summaries = [
        MemorySummary(summary="The student was gentle.", facts=["Student is called Asha"])
    ]
    talk("My name is Asha.")
    for n in range(13):
        talk(f"Line {n}")
    assert len(llm.summary_calls) == 1
    assert "My name is Asha." in llm.summary_calls[0][1].content
    assert "Student is called Asha" in system_prompt(llm)
    assert len(llm.calls[-1]) < 20  # older turns are no longer sent verbatim
    detail = client.get(f"/api/sessions/{session['session_id']}", headers=auth).json()
    assert len(detail["messages"]) == 29  # the transcript itself is complete


def test_failed_summary_keeps_full_history(talk, llm):
    llm.summaries = [LLMError() for _ in range(5)]
    talk("My name is Asha.")
    for n in range(13):
        assert talk(f"Line {n}").status_code == 200
    assert any(m.content == "My name is Asha." for m in llm.calls[-1])
