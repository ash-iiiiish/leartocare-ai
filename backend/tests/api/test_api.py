import logging

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


def test_health_reports_missing_key(client):
    assert client.get("/api/health").json() == {
        "status": "ok",
        "llm_provider": "groq",
        "llm_configured": False,
    }


def test_health_never_returns_the_key():
    client = TestClient(create_app(make_settings(groq_api_key="secret-value")))
    response = client.get("/api/health")
    assert response.json()["llm_configured"] is True
    assert "secret-value" not in response.text


def test_create_session(client):
    response = client.post("/api/sessions", json={})
    assert response.status_code == 201
    body = response.json()
    assert body["session_status"] == "active"
    assert body["persona"]["name"] == "Margaret"
    assert body["message"]["speaker"] == "margaret"
    assert body["resident"] == {"mood": "hesitant"}
    assert body["trainer_escalation"] is False


def test_get_session_hides_internal_state(client, session, auth):
    body = client.get(f"/api/sessions/{session['session_id']}", headers=auth).json()
    assert len(body["messages"]) == 1
    assert "token_hash" not in body and "trust" not in body["resident"]


def test_pause_resume_flow(client, session, auth):
    url = f"/api/sessions/{session['session_id']}"
    assert client.post(f"{url}/pause", headers=auth).json()["session_status"] == "paused"
    assert client.post(f"{url}/pause", headers=auth).status_code == 409
    assert client.post(f"{url}/resume", headers=auth).json()["session_status"] == "active"
    response = client.post(f"{url}/resume", headers=auth)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_session_state"


def test_invalid_session(client, auth):
    response = client.get("/api/sessions/does-not-exist", headers=auth)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "session_not_found"


def test_missing_token(client, session):
    assert client.get(f"/api/sessions/{session['session_id']}").status_code == 401


def test_validation_error_does_not_echo_input(client):
    response = client.post("/api/sessions", json={"persona_id": "PRIVATE TEXT"})
    assert response.status_code == 422
    assert "PRIVATE" not in response.text


def test_extra_fields_rejected(client):
    assert client.post("/api/sessions", json={"admin": True}).status_code == 422


def test_oversized_body(client):
    response = client.post("/api/sessions", content=b"x" * 20_000)
    assert response.status_code == 413


def test_oversized_chunked_body(client):
    response = client.post("/api/sessions", content=iter([b"x" * 10_000, b"x" * 10_000]))
    assert response.status_code == 413


def test_session_creation_rate_limit():
    client = TestClient(create_app(make_settings(session_create_limit_per_minute=2)))
    codes = [client.post("/api/sessions").status_code for _ in range(3)]
    assert codes == [201, 201, 429]


def test_cors_allows_only_configured_origins(client):
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:5500"})
    other = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5500"
    assert "access-control-allow-origin" not in other.headers


def test_logs_hold_no_tokens_or_conversation(client, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        body = client.post("/api/sessions").json()
    assert "session_created" in caplog.text
    assert body["session_token"] not in caplog.text
    assert body["message"]["text"] not in caplog.text


def test_unexpected_error_leaks_nothing(caplog):
    app = create_app(make_settings())

    def boom(*_):
        raise RuntimeError("PRIVATE conversation text")

    app.state.session_service.create = boom
    # raise_server_exceptions defaults to True, so this also proves nothing is re-raised.
    response = TestClient(app).post("/api/sessions", headers={"Origin": "http://localhost:5500"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert response.headers["access-control-allow-origin"] == "http://localhost:5500"
    assert "PRIVATE" not in response.text + caplog.text
    assert "RuntimeError" in caplog.text
