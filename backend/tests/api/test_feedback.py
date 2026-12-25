"""Phase 7: feedback generation and incomplete sessions."""

import pytest

from app.core.exceptions import LLMError
from app.schemas.llm_outputs import (
    AssessmentOutput,
    DimensionOutput,
    EvidenceOutput,
    SafetyAssessment,
)


def assessment(message_id="m2", quote="warm towel"):
    dimension = DimensionOutput(
        score=8,
        explanation="Gentle and patient.",
        positives=["Offered comfort"],
        improvements=["Offer a choice of time"],
        evidence=[EvidenceOutput(message_id=message_id, quote=quote)],
    )
    return AssessmentOutput(communication=dimension, consent=dimension, dignity=dimension)


@pytest.fixture
def url(session):
    return f"/api/sessions/{session['session_id']}"


def talk(client, url, auth, turns=3):
    for n in range(turns):
        body = {"text": "Would a warm towel help?", "client_message_id": f"message-{n:04d}"}
        assert client.post(f"{url}/messages", json=body, headers=auth).status_code == 200


def test_feedback_with_verified_evidence(client, url, auth, llm):
    talk(client, url, auth)
    llm.assessments = [assessment(quote="Warm towel!")]
    body = client.post(f"{url}/end", headers=auth).json()
    assert body["session_status"] == "ended"
    result = body["assessment"]
    assert result["status"] == "complete"
    assert [result[k]["score"] for k in ("communication", "consent", "dignity")] == [8, 8, 8]
    # Repeating the call returns the stored result without asking again.
    assert client.post(f"{url}/end", headers=auth).json()["assessment"] == result
    assert len(llm.assessment_calls) == 1
    assert client.get(url, headers=auth).json()["assessment"] == result


@pytest.mark.parametrize(
    "bad",
    [
        assessment(quote="you must shower now"),  # not said
        assessment(message_id="m1", quote="shower"),  # Margaret's line
        assessment(message_id="m99"),  # no such message
    ],
)
def test_invented_evidence_gets_no_score(client, url, auth, llm, bad):
    talk(client, url, auth)
    llm.assessments = [bad, bad]
    result = client.post(f"{url}/end", headers=auth).json()["assessment"]
    assert result["status"] == "incomplete" and result["reason"] == "no_evidence"
    assert result["consent"]["score"] is None
    assert len(llm.assessment_calls) == 2


def test_too_short_is_not_scored(client, url, auth, llm):
    talk(client, url, auth, turns=2)
    result = client.post(f"{url}/end", headers=auth).json()["assessment"]
    assert result == {
        "status": "incomplete",
        "reason": "insufficient",
        "communication": None,
        "consent": None,
        "dignity": None,
    }
    assert llm.assessment_calls == []


def test_distress_is_not_scored(client, url, auth, llm):
    talk(client, url, auth)
    llm.safety = [SafetyAssessment(level="distress", reason_code="acute_distress")]
    body = {"text": "I can't cope.", "client_message_id": "message-help"}
    client.post(f"{url}/messages", json=body, headers=auth)
    result = client.post(f"{url}/end", headers=auth).json()["assessment"]
    assert result["reason"] == "support" and llm.assessment_calls == []


def test_model_failure_leaves_session_open(client, url, auth, llm):
    talk(client, url, auth)
    llm.assessments = [LLMError()]
    assert client.post(f"{url}/end", headers=auth).status_code == 502
    assert client.get(url, headers=auth).json()["session_status"] == "active"
    llm.assessments = [assessment()]
    assert client.post(f"{url}/end", headers=auth).status_code == 200


def test_flag_and_delete(client, url, auth):
    assert client.post(f"{url}/messages/m1/flag", headers=auth).status_code == 204
    assert client.post(f"{url}/messages/m9/flag", headers=auth).status_code == 404
    assert client.delete(url, headers=auth).status_code == 204
    assert client.get(url, headers=auth).status_code == 404


def test_flagged_session_cannot_be_deleted(client, url, auth):
    client.post(f"{url}/support", headers=auth)
    assert client.delete(url, headers=auth).status_code == 409
