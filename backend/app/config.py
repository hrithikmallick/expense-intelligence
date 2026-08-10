from functools import lru_cache
from os import getenv

from dotenv import load_dotenv

load_dotenv()


@lru_cache
def database_url() -> str:
    return getenv(
        "DATABASE_URL",
        "postgresql://expense_ai:expense_ai@127.0.0.1:5433/expense_ai",
    )


@lru_cache
def session_ttl_hours() -> int:
    return int(getenv("SESSION_TTL_HOURS", "72"))


@lru_cache
def cookie_secure() -> bool:
    """Must be true behind HTTPS in production; local dev runs on plain http."""
    return getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"


@lru_cache
def seed_demo_data() -> bool:
    """Gives each new account demo transactions so the dashboard is not empty."""
    return getenv("SEED_DEMO_DATA", "true").lower() == "true"


@lru_cache
def google_client_config() -> dict:
    return {
        "web": {
            "client_id": getenv("GOOGLE_CLIENT_ID", ""),
            "client_secret": getenv("GOOGLE_CLIENT_SECRET", ""),
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }


@lru_cache
def google_auth_redirect_uri() -> str:
    return getenv("GOOGLE_AUTH_REDIRECT_URI", "http://localhost:8000/auth/google/callback")


@lru_cache
def google_gmail_redirect_uri() -> str:
    return getenv("GOOGLE_GMAIL_REDIRECT_URI", "http://localhost:8000/gmail/callback")


@lru_cache
def oauth_token_key() -> str:
    return getenv("OAUTH_TOKEN_KEY", "")


@lru_cache
def frontend_url() -> str:
    return getenv("FRONTEND_URL", "http://localhost:5173")
