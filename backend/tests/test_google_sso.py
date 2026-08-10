from fastapi.testclient import TestClient
from google.auth import exceptions as google_exceptions

from tests.conftest import requires_db


@requires_db
def test_google_start_sets_state_cookie(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        "app.main.authorization_url",
        lambda: ("https://accounts.test/auth", "state-1"),
    )
    response = client.get("/auth/google/start")
    assert response.json() == {"authorization_url": "https://accounts.test/auth"}
    assert "google_oauth_state=state-1" in response.headers["set-cookie"]


@requires_db
def test_google_callback_rejects_bad_state(client: TestClient):
    response = client.get("/auth/google/callback?code=abc&state=bad")
    assert response.status_code == 400


@requires_db
def test_google_callback_handles_verification_failure(client: TestClient, monkeypatch):
    def fail_verify(_):
        raise google_exceptions.InvalidValue("clock skew")

    monkeypatch.setattr("app.main.verified_profile", fail_verify)
    client.cookies.set("google_oauth_state", "state-1")
    response = client.get("/auth/google/callback?code=abc&state=state-1")
    assert response.status_code == 400
    assert response.json()["detail"] == "Google sign-in verification failed"


@requires_db
def test_google_callback_creates_session(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        "app.main.verified_profile",
        lambda _: {
            "sub": "google-user-1",
            "email": "google@example.com",
            "email_verified": True,
            "name": "Google User",
        },
    )
    client.cookies.set("google_oauth_state", "state-1")
    response = client.get(
        "/auth/google/callback?code=abc&state=state-1",
        follow_redirects=False,
    )
    assert response.status_code == 307
    assert response.headers["location"] == "http://localhost:5173"
    assert client.get("/auth/me").json()["email"] == "google@example.com"
