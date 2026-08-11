import os

from google.auth.transport import requests
from google.oauth2 import id_token
from google_auth_oauthlib.flow import Flow

from app.config import google_auth_redirect_uri, google_client_config

SCOPES = ["openid", "https://www.googleapis.com/auth/userinfo.email", "https://www.googleapis.com/auth/userinfo.profile"]


def google_flow() -> Flow:
    flow = Flow.from_client_config(google_client_config(), scopes=SCOPES)
    flow.redirect_uri = google_auth_redirect_uri()
    return flow


def authorization_url() -> tuple[str, str]:
    flow = google_flow()
    url, state = flow.authorization_url(prompt="select_account")
    return url, state


def verified_profile(code: str) -> dict:
    # Google can return a superset of already-granted scopes for the same OAuth app.
    # SSO only depends on the ID token, so tolerate extra scopes such as Gmail.
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
    flow = google_flow()
    flow.fetch_token(code=code)
    return id_token.verify_oauth2_token(
        flow.credentials.id_token,
        requests.Request(),
        google_client_config()["web"]["client_id"],
        clock_skew_in_seconds=10,
    )
