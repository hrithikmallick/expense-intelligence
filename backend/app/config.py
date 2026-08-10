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
