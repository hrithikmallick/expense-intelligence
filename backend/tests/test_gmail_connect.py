from datetime import UTC, datetime

from fastapi.testclient import TestClient

from tests.conftest import register, requires_db


@requires_db
def test_gmail_status_starts_disconnected(client: TestClient, account: dict):
    register(client, account)
    assert client.get("/gmail/status").json() == {"status": "disconnected"}


@requires_db
def test_gmail_connect_sets_state_cookie(client: TestClient, account: dict, monkeypatch):
    register(client, account)
    monkeypatch.setattr(
        "app.main.gmail_authorization_url",
        lambda: ("https://accounts.test/gmail", "gmail-state-1"),
    )

    response = client.get("/gmail/connect")

    assert response.json() == {"authorization_url": "https://accounts.test/gmail"}
    assert "gmail_oauth_state=gmail-state-1" in response.headers["set-cookie"]


@requires_db
def test_gmail_callback_stores_connected_account(client: TestClient, account: dict, monkeypatch):
    register(client, account)
    monkeypatch.setattr(
        "app.main.gmail_refresh_token",
        lambda _: ("refresh-token-1", datetime(2026, 8, 10, tzinfo=UTC)),
    )
    client.cookies.set("gmail_oauth_state", "gmail-state-1")

    response = client.get(
        "/gmail/callback?code=abc&state=gmail-state-1",
        follow_redirects=False,
    )

    assert response.status_code == 307
    status = client.get("/gmail/status").json()
    assert status["status"] == "connected"
    assert status["email"] == account["email"]


@requires_db
def test_gmail_callback_redirects_home_on_success(client: TestClient, account: dict, monkeypatch):
    register(client, account)
    monkeypatch.setattr(
        "app.main.gmail_refresh_token",
        lambda _: ("refresh-token-1", datetime(2026, 8, 10, tzinfo=UTC)),
    )
    client.cookies.set("gmail_oauth_state", "gmail-state-1")

    response = client.get(
        "/gmail/callback?code=abc&state=gmail-state-1", follow_redirects=False
    )

    location = response.headers["location"]
    assert "gmail=connected" in location
    # The query has to sit before the fragment or the browser swallows it.
    assert location.index("?") < location.index("#")


@requires_db
def test_gmail_callback_returns_the_user_to_the_app_on_bad_state(
    client: TestClient, account: dict
):
    """A browser navigation must never end on a raw JSON error page."""
    register(client, account)
    response = client.get("/gmail/callback?code=abc&state=bad", follow_redirects=False)

    assert response.status_code == 307
    assert "gmail_error=" in response.headers["location"]
    assert client.get("/gmail/status").json() == {"status": "disconnected"}


@requires_db
def test_gmail_callback_reports_a_missing_refresh_token(
    client: TestClient, account: dict, monkeypatch
):
    register(client, account)
    monkeypatch.setattr("app.main.gmail_refresh_token", lambda _: (None, None))
    client.cookies.set("gmail_oauth_state", "gmail-state-1")

    response = client.get(
        "/gmail/callback?code=abc&state=gmail-state-1", follow_redirects=False
    )

    assert "gmail_error=" in response.headers["location"]
    assert client.get("/gmail/status").json() == {"status": "disconnected"}


def test_gmail_consent_requests_only_read_only_scope(monkeypatch):
    """include_granted_scopes would silently re-grant the SSO scopes here."""
    captured = {}

    class FakeFlow:
        redirect_uri = None

        def authorization_url(self, **kwargs):
            captured.update(kwargs)
            return "https://accounts.test/gmail", "state-1"

    monkeypatch.setattr("app.google.gmail.gmail_flow", lambda: FakeFlow())
    from app.google.gmail import authorization_url as gmail_url

    gmail_url()
    assert "include_granted_scopes" not in captured
    assert captured["access_type"] == "offline"


def test_scope_superset_from_google_is_accepted(monkeypatch):
    """Google returns every scope already granted to the client, not just ours.

    oauthlib treats that widening as fatal, which surfaced as a 500 on the callback.
    """
    from app.google import gmail as gmail_module

    class FakeCredentials:
        refresh_token = "refresh-1"
        expiry = None
        scopes = ["email", "openid", "profile", gmail_module.GMAIL_READONLY_SCOPE]

    class FakeFlow:
        credentials = FakeCredentials()

        def fetch_token(self, code):
            return None

    monkeypatch.setattr(gmail_module, "gmail_flow", lambda: FakeFlow())
    token, _ = gmail_module.refresh_token("code-1")
    assert token == "refresh-1"


def test_missing_gmail_scope_is_rejected(monkeypatch):
    from fastapi import HTTPException

    from app.google import gmail as gmail_module

    class FakeCredentials:
        refresh_token = "refresh-1"
        expiry = None
        scopes = ["email", "openid"]

    class FakeFlow:
        credentials = FakeCredentials()

        def fetch_token(self, code):
            return None

    monkeypatch.setattr(gmail_module, "gmail_flow", lambda: FakeFlow())
    try:
        gmail_module.refresh_token("code-1")
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "not granted" in exc.detail
    else:
        raise AssertionError("expected the missing Gmail scope to be rejected")
