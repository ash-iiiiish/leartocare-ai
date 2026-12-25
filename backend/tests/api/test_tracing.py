"""Each component is traced, and text stays out unless asked for."""

import pytest
from fastapi.testclient import TestClient

from app.core import tracing
from app.llm.mock_provider import MockProvider
from app.main import create_app
from tests.conftest import make_settings

SECRET = "purple-umbrella"


class FakeLangSmith:
    """Stands in for langsmith.Client and keeps what would have been sent."""

    tracing_queue = None
    otel_exporter = None

    def __init__(self):
        self.runs: dict = {}

    def create_run(self, **run):
        self.runs.setdefault(run["id"], {}).update(run)

    def update_run(self, run_id=None, **run):
        self.runs.setdefault(run_id or run["id"], {}).update(
            {k: v for k, v in run.items() if v is not None}
        )

    def flush(self):
        pass

    def named(self, name):
        return [r for r in self.runs.values() if r.get("name") == name]


@pytest.fixture(autouse=True)
def reset_tracing():
    yield
    tracing.configure(make_settings())


def run_session(content: bool, turns=3, llm=None):
    fake = FakeLangSmith()
    llm = llm or MockProvider()
    client = TestClient(create_app(make_settings(), llm=llm))
    tracing.configure(
        make_settings(langsmith_tracing=True, langsmith_trace_content=content), client=fake
    )
    session = client.post("/api/sessions").json()
    url = f"/api/sessions/{session['session_id']}"
    auth = {"X-Session-Token": session["session_token"]}
    statuses = []
    for n in range(turns):
        body = {"text": f"Would a {SECRET} help?", "client_message_id": f"message-{n:04d}"}
        statuses.append(client.post(f"{url}/messages", json=body, headers=auth).status_code)
    client.post(f"{url}/end", headers=auth)
    return fake, session, statuses


def test_components_are_nested_under_the_turn():
    fake, session, _ = run_session(content=False)
    turn = fake.named("conversation_turn")[0]
    for name in ("safety_check", "communication_analysis", "resident_state", "character_reply"):
        assert fake.named(name)[0]["parent_run_id"] == turn["id"], name
    reply = fake.named("character_reply")[0]
    assert fake.named("reply_guard")[0]["parent_run_id"] == reply["id"]
    assert fake.named("llm:ResidentReply")[0]["run_type"] == "llm"
    assert fake.named("safety_check")[0]["outputs"] == {"level": "none", "source": "model"}
    assert turn["extra"]["metadata"]["thread_id"] == session["session_id"]
    assert fake.named("session_feedback") and fake.named("evidence_check")


def test_text_and_token_are_left_out_by_default():
    fake, session, _ = run_session(content=False)
    sent = repr(fake.runs)
    assert SECRET not in sent
    assert "Oh dear" not in sent and "shower" not in sent.lower()
    assert session["session_token"] not in sent


def test_text_is_included_when_asked_for():
    fake, session, _ = run_session(content=True)
    assert SECRET in repr(fake.named("conversation_turn")[0]["inputs"])
    assert session["session_token"] not in repr(fake.runs)


def test_errors_record_only_their_type():
    llm = MockProvider()
    llm.replies = [RuntimeError(f"boom {SECRET}")]
    fake, _, statuses = run_session(content=False, turns=1, llm=llm)
    assert statuses == [500]
    assert fake.named("conversation_turn")[0]["error"] == "RuntimeError"
    assert SECRET not in repr(fake.runs)


def test_off_without_a_key():
    tracing.configure(make_settings(langsmith_tracing=True))
    with tracing.span("anything") as run:
        run.output(ok=True)
    assert tracing._tracer is None
