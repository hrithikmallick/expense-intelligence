from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import database_url
from app.main import app


def database_available() -> bool:
    try:
        psycopg.connect(database_url(), connect_timeout=3).close()
    except psycopg.Error:
        return False
    return True


requires_db = pytest.mark.skipif(
    not database_available(), reason="Postgres is not running (docker compose up -d postgres)"
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Each client keeps its own cookie jar, so one per simulated user."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def account() -> dict:
    return {
        "email": f"test-{uuid4().hex}@example.com",
        "password": "correct-horse-battery",
        "display_name": "Test User",
    }


def register(client: TestClient, account: dict):
    return client.post("/auth/register", json=account)
