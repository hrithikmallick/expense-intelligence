import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import register, requires_db

PROTECTED = [
    ("get", "/transactions"),
    ("get", "/dashboard/summary"),
    ("get", "/subscriptions"),
    ("get", "/ingestion-jobs"),
    ("get", "/auth/me"),
]

pytestmark = requires_db


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_protected_routes_reject_anonymous_callers(client: TestClient, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_chat_rejects_anonymous_callers(client: TestClient):
    assert client.post("/agent/chat", json={"message": "hi"}).status_code == 401


def test_health_stays_public(client: TestClient):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_signs_the_user_in(client: TestClient, account):
    response = register(client, account)
    assert response.status_code == 201
    assert response.json()["email"] == account["email"]
    assert "password_hash" not in response.json()
    assert client.get("/auth/me").json()["display_name"] == "Test User"


def test_session_cookie_is_http_only(client: TestClient, account):
    header = register(client, account).headers["set-cookie"]
    assert "httponly" in header.lower()
    assert "samesite=lax" in header.lower()


def test_duplicate_email_is_rejected(client: TestClient, account):
    register(client, account)
    assert register(client, account).status_code == 409


def test_login_requires_the_right_password(client: TestClient, account):
    register(client, account)
    wrong = {"email": account["email"], "password": "not-the-password"}
    assert client.post("/auth/login", json=wrong).status_code == 401
    right = {"email": account["email"], "password": account["password"]}
    assert client.post("/auth/login", json=right).status_code == 200


def test_login_is_case_insensitive_on_email(client: TestClient, account):
    register(client, account)
    payload = {"email": account["email"].upper(), "password": account["password"]}
    assert client.post("/auth/login", json=payload).status_code == 200


def test_short_passwords_are_rejected(client: TestClient, account):
    assert register(client, {**account, "password": "short"}).status_code == 422


def test_invalid_email_is_rejected(client: TestClient, account):
    assert register(client, {**account, "email": "not-an-email"}).status_code == 422


def test_logout_invalidates_the_session(client: TestClient, account):
    register(client, account)
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401


def test_users_cannot_see_each_others_transactions(client: TestClient, account):
    register(client, account)
    statement = "date,merchant,amount\n2026-08-04,Blinkit,777\n"
    upload = client.post("/uploads/statements", files={"file": ("stmt.csv", statement, "text/csv")})
    assert upload.json()["records_imported"] == 1
    assert any(txn["merchant"] == "Blinkit" for txn in client.get("/transactions").json())

    with TestClient(app) as other:
        register(other, {**account, "email": f"other-{account['email']}"})
        merchants = [txn["merchant"] for txn in other.get("/transactions").json()]
        assert "Blinkit" not in merchants
        assert other.get("/ingestion-jobs").json() == []


def test_users_cannot_edit_each_others_transactions(client: TestClient, account):
    register(client, account)
    victim_txn = client.get("/transactions").json()[0]
    with TestClient(app) as attacker:
        register(attacker, {**account, "email": f"attacker-{account['email']}"})
        response = attacker.patch(
            f"/transactions/{victim_txn['id']}", json={"category": "Hijacked"}
        )
    assert response.status_code == 404
    unchanged = next(t for t in client.get("/transactions").json() if t["id"] == victim_txn["id"])
    assert unchanged["category"] == victim_txn["category"]


def test_users_can_delete_their_own_transaction(client: TestClient, account):
    register(client, account)
    victim_txn = client.get("/transactions").json()[0]
    assert client.delete(f"/transactions/{victim_txn['id']}").status_code == 204
    assert all(t["id"] != victim_txn["id"] for t in client.get("/transactions").json())


def test_users_cannot_delete_each_others_transactions(client: TestClient, account):
    register(client, account)
    victim_txn = client.get("/transactions").json()[0]
    with TestClient(app) as attacker:
        register(attacker, {**account, "email": f"attacker-delete-{account['email']}"})
        response = attacker.delete(f"/transactions/{victim_txn['id']}")
    assert response.status_code == 404
    assert any(t["id"] == victim_txn["id"] for t in client.get("/transactions").json())


def test_dashboard_totals_only_count_the_current_user(client: TestClient, account):
    register(client, account)
    summary = client.get("/dashboard/summary").json()
    transactions = client.get("/transactions").json()
    assert summary["transaction_count"] == len(transactions)
    assert float(summary["total_spending"]) == pytest.approx(
        sum(float(txn["amount"]) for txn in transactions)
    )


def test_dashboard_includes_month_comparison(client: TestClient, account):
    register(client, account)
    summary = client.get("/dashboard/summary").json()
    assert {
        "current_month_spending",
        "previous_month_spending",
        "month_over_month_difference",
    } <= set(summary)
    assert float(summary["month_over_month_difference"]) == pytest.approx(
        float(summary["current_month_spending"]) - float(summary["previous_month_spending"])
    )
