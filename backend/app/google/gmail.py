import os

import requests
from fastapi import HTTPException
from google_auth_oauthlib.flow import Flow

from app.config import google_client_config, google_gmail_redirect_uri

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
SCOPES = [GMAIL_READONLY_SCOPE]
PROFILE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/profile"


def gmail_flow() -> Flow:
    flow = Flow.from_client_config(google_client_config(), scopes=SCOPES)
    flow.redirect_uri = google_gmail_redirect_uri()
    return flow


def authorization_url() -> tuple[str, str]:
    # No include_granted_scopes: this consent must ask for Gmail read-only alone,
    # not silently re-grant the SSO scopes on top of it.
    flow = gmail_flow()
    url, state = flow.authorization_url(access_type="offline", prompt="consent")
    return url, state


def account_address(access_token: str) -> str:
    """The address of the mailbox that was actually authorized.

    This has to come from Google, not from the signed-in user's email. They are often
    different accounts, and using the app login as the identity collapses every Gmail
    a user connects onto one row.
    """
    try:
        response = requests.get(
            PROFILE_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        response.raise_for_status()
        address = response.json().get("emailAddress")
    except (requests.RequestException, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Could not read the Gmail account address from Google. Try again.",
        ) from exc
    if not address:
        raise HTTPException(
            status_code=400,
            detail="Google did not return the Gmail account address. Try again.",
        )
    return address


def exchange_code(code: str) -> tuple[str, str, object]:
    """Exchanges the callback code for (refresh token, mailbox address, expiry).

    Google returns every scope already granted to this client, so when the user has
    also signed in with Google SSO the response is a superset of what we asked for.
    oauthlib treats any scope change as fatal, so relax that check and verify the one
    scope we actually depend on ourselves.
    """
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
    flow = gmail_flow()
    try:
        flow.fetch_token(code=code)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Google rejected the Gmail authorization. Please try connecting again.",
        ) from exc

    credentials = flow.credentials
    if GMAIL_READONLY_SCOPE not in set(credentials.scopes or []):
        raise HTTPException(
            status_code=400,
            detail="Gmail read-only permission was not granted. Approve it to connect Gmail.",
        )
    address = account_address(credentials.token)
    return credentials.refresh_token, address, credentials.expiry
