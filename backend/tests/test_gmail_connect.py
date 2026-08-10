from datetime import UTC, datetime

from fastapi.testclient import TestClient

from tests.conftest import register, requires_db

EXPIRY = datetime(2026, 8, 10, tzinfo=UTC)


def fake_exchange(address: str, token: str = "refresh-token-1"):
    return lambda _code: (token, address, EXPIRY)


def connect_mailbox(client: TestClient, monkeypatch, address: str, state: str = "s1"):
    monkeypatch.setattr("app.main.gmail_exchange_code", fake_exchange(address))
    client.cookies.set("gmail_oauth_state", state)
    return client.get(f"/gmail/callback?code=abc&state={state}", follow_redirects=False)


@requires_db
def test_gmail_status_starts_disconnected(client: TestClient, account: dict):
    register(client, account)
    assert client.get("/gmail/status").json() == {"status": "disconnected"}
    assert client.get("/gmail/accounts").json() == []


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
def test_gmail_callback_stores_the_authorized_mailbox(
    client: TestClient, account: dict, monkeypatch
):
    """The stored address must be the mailbox Google reports, not the app login."""
    register(client, account)
    connect_mailbox(client, monkeypatch, "work.inbox@gmail.com")

    status = client.get("/gmail/status").json()
    assert status["status"] == "connected"
    assert status["email"] == "work.inbox@gmail.com"
    assert status["email"] != account["email"]


@requires_db
def test_a_user_can_connect_several_mailboxes(client: TestClient, account: dict, monkeypatch):
    register(client, account)
    connect_mailbox(client, monkeypatch, "personal@gmail.com", state="s1")
    connect_mailbox(client, monkeypatch, "work@gmail.com", state="s2")

    addresses = {row["email"] for row in client.get("/gmail/accounts").json()}
    assert addresses == {"personal@gmail.com", "work@gmail.com"}


@requires_db
def test_reconnecting_the_same_mailbox_does_not_duplicate_it(
    client: TestClient, account: dict, monkeypatch
):
    register(client, account)
    connect_mailbox(client, monkeypatch, "personal@gmail.com", state="s1")
    connect_mailbox(client, monkeypatch, "personal@gmail.com", state="s2")

    assert len(client.get("/gmail/accounts").json()) == 1


@requires_db
def test_disconnecting_one_mailbox_leaves_the_others(
    client: TestClient, account: dict, monkeypatch
):
    register(client, account)
    connect_mailbox(client, monkeypatch, "personal@gmail.com", state="s1")
    connect_mailbox(client, monkeypatch, "work@gmail.com", state="s2")

    accounts = client.get("/gmail/accounts").json()
    target = next(row for row in accounts if row["email"] == "personal@gmail.com")
    assert client.delete(f"/gmail/accounts/{target['id']}").status_code == 204

    remaining = [row["email"] for row in client.get("/gmail/accounts").json()]
    assert remaining == ["work@gmail.com"]


@requires_db
def test_one_user_cannot_disconnect_another_users_mailbox(
    client: TestClient, account: dict, monkeypatch
):
    from app.main import app

    register(client, account)
    connect_mailbox(client, monkeypatch, "victim@gmail.com")
    victim_account = client.get("/gmail/accounts").json()[0]

    with TestClient(app) as attacker:
        register(attacker, {**account, "email": f"attacker-{account['email']}"})
        assert attacker.delete(f"/gmail/accounts/{victim_account['id']}").status_code == 404

    assert len(client.get("/gmail/accounts").json()) == 1


@requires_db
def test_connecting_records_a_data_source(client: TestClient, account: dict, monkeypatch):
    from app.db import connect

    user_id = register(client, account).json()["id"]
    connect_mailbox(client, monkeypatch, "personal@gmail.com")

    with connect() as conn:
        sources = conn.execute(
            "select label from data_sources where user_id = %s and kind = 'gmail'",
            (user_id,),
        ).fetchall()
    assert [row["label"] for row in sources] == ["personal@gmail.com"]


@requires_db
def test_gmail_callback_redirects_home_on_success(client: TestClient, account: dict, monkeypatch):
    register(client, account)
    response = connect_mailbox(client, monkeypatch, "personal@gmail.com")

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
    monkeypatch.setattr("app.main.gmail_exchange_code", lambda _: (None, None, None))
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


def fake_flow(scopes):
    from app.google import gmail as gmail_module

    class FakeCredentials:
        refresh_token = "refresh-1"
        token = "access-1"
        expiry = None

    FakeCredentials.scopes = scopes

    class FakeFlow:
        credentials = FakeCredentials()

        def fetch_token(self, code):
            return None

    return gmail_module, FakeFlow


def test_scope_superset_from_google_is_accepted(monkeypatch):
    """Google returns every scope already granted to the client, not just ours.

    oauthlib treats that widening as fatal, which surfaced as a 500 on the callback.
    """
    from app.google import gmail as gmail_module

    module, flow = fake_flow(["email", "openid", gmail_module.GMAIL_READONLY_SCOPE])
    monkeypatch.setattr(module, "gmail_flow", lambda: flow())
    monkeypatch.setattr(module, "account_address", lambda _token: "personal@gmail.com")

    token, address, _ = module.exchange_code("code-1")
    assert token == "refresh-1"
    assert address == "personal@gmail.com"


def test_missing_gmail_scope_is_rejected(monkeypatch):
    from fastapi import HTTPException

    module, flow = fake_flow(["email", "openid"])
    monkeypatch.setattr(module, "gmail_flow", lambda: flow())

    try:
        module.exchange_code("code-1")
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "not granted" in exc.detail
    else:
        raise AssertionError("expected the missing Gmail scope to be rejected")


def test_unreadable_profile_is_a_clear_error(monkeypatch):
    import requests
    from fastapi import HTTPException

    from app.google import gmail as gmail_module

    def boom(*_args, **_kwargs):
        raise requests.RequestException("network down")

    monkeypatch.setattr(gmail_module.requests, "get", boom)
    try:
        gmail_module.account_address("access-1")
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "Could not read the Gmail account address" in exc.detail
    else:
        raise AssertionError("expected a clear error when the profile call fails")
