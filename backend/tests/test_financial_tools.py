from decimal import Decimal

from fastapi.testclient import TestClient

from app.tools.financial import (
    TransactionFilters,
    calculate_spending,
    find_subscriptions,
    get_category_breakdown,
    get_merchant_breakdown,
    search_transactions,
)
from tests.conftest import register, requires_db

pytestmark = requires_db


def user_id(client: TestClient, account) -> str:
    register(client, account)
    return client.get("/auth/me").json()["id"]


def test_search_transactions_filters_safely(client: TestClient, account):
    uid = user_id(client, account)
    rows = search_transactions(
        uid,
        TransactionFilters(merchant="Amazon", min_amount=Decimal("1000")),
    )
    assert len(rows) == 1
    assert rows[0]["merchant"] == "Amazon"


def test_calculate_spending_returns_total_and_count(client: TestClient, account):
    uid = user_id(client, account)
    result = calculate_spending(uid, TransactionFilters(category="Food and Dining"))
    assert result["transaction_count"] == 1
    assert result["total"] == Decimal("1240.00")


def test_breakdown_tools_group_backend_data(client: TestClient, account):
    uid = user_id(client, account)
    assert get_category_breakdown(uid)["Shopping"] == Decimal("5299.00")
    assert get_merchant_breakdown(uid)["Netflix"] == Decimal("1947.00")


def test_find_subscriptions_uses_existing_detection(client: TestClient, account):
    uid = user_id(client, account)
    assert any(item["merchant"] == "Netflix" for item in find_subscriptions(uid))
