import os

from fastapi import HTTPException
from google_auth_oauthlib.flow import Flow

from app.config import google_client_config, google_gmail_redirect_uri

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
SCOPES = [GMAIL_READONLY_SCOPE]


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


def refresh_token(code: str) -> tuple[str, object]:
    """Exchanges the callback code for a refresh token.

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
    return credentials.refresh_token, credentials.expiry
