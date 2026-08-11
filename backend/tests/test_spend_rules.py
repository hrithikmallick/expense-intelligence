"""Rule B: money moved between the user's own accounts is never spending.

Without this, a user who uploads both a bank statement and a credit-card statement
sees roughly double their real spend, because the card bill payment on the bank
statement duplicates every purchase on the card statement.
"""

from decimal import Decimal

from app.db import connect
from app.repositories import (
    create_data_source,
    dashboard_summary,
    insert_transactions,
    list_transactions,
)
from app.tools.financial import (
    TransactionFilters,
    calculate_spending,
    get_category_breakdown,
    search_transactions,
)
from tests.conftest import register, requires_db

pytestmark = requires_db


def row(merchant, amount, category="Shopping", **overrides):
    return {
        "transaction_date": "2026-08-12",
        "merchant_raw": merchant,
        "merchant": merchant,
        "amount": amount,
        "category": category,
        "source": "test",
        "confidence": "0.90",
        **overrides,
    }


def seed(user_id, rows):
    source = create_data_source(user_id, "upload_statement", "test.csv")
    insert_transactions(user_id, rows, data_source_id=source["id"])


def fresh_user(client, account):
    """Registering seeds demo rows, so clear them to assert on exact figures."""
    user_id = register(client, account).json()["id"]
    with connect() as conn:
        conn.execute("delete from transactions where user_id = %s", (user_id,))
    return user_id


def test_transfers_are_excluded_from_every_total(client, account):
    user_id = fresh_user(client, account)
    seed(
        user_id,
        [
            row("Swiggy", 1000, "Food and Dining"),
            row("HDFC CARD PAYMENT", 48300, "Transfers", transaction_type="transfer"),
        ],
    )

    summary = dashboard_summary(user_id)
    assert summary["total_spending"] == Decimal("1000.00")
    assert summary["transaction_count"] == 1
    assert summary["excluded_transfer_count"] == 1
    assert "Transfers" not in summary["category_breakdown"]


def test_the_ledger_still_shows_transfers(client, account):
    """Excluded from totals is not the same as hidden."""
    user_id = fresh_user(client, account)
    seed(
        user_id,
        [
            row("Swiggy", 1000, "Food and Dining"),
            row("HDFC CARD PAYMENT", 48300, "Transfers", transaction_type="transfer"),
        ],
    )

    assert len(list_transactions(user_id)) == 2
    assert len(list_transactions(user_id, spend_only=True)) == 1
    assert len(dashboard_summary(user_id)["recent_transactions"]) == 2


def test_income_and_refunds_do_not_inflate_spending(client, account):
    user_id = fresh_user(client, account)
    seed(
        user_id,
        [
            row("Swiggy", 1000, "Food and Dining"),
            row("ACME SALARY", 90000, "Income", transaction_type="income", direction="credit"),
            row("Amazon Refund", 2500, "Shopping", transaction_type="refund", direction="credit"),
        ],
    )
    assert dashboard_summary(user_id)["total_spending"] == Decimal("1000.00")


def test_fees_do_count_as_spending(client, account):
    user_id = fresh_user(client, account)
    seed(
        user_id,
        [
            row("Swiggy", 1000, "Food and Dining"),
            row("ANNUAL CARD FEE", 500, "Fees", transaction_type="fee"),
        ],
    )
    assert dashboard_summary(user_id)["total_spending"] == Decimal("1500.00")


def test_agent_tools_apply_the_same_rule(client, account):
    """The assistant must not report a different number than the dashboard."""
    user_id = fresh_user(client, account)
    seed(
        user_id,
        [
            row("Swiggy", 1000, "Food and Dining"),
            row("HDFC CARD PAYMENT", 48300, "Transfers", transaction_type="transfer"),
        ],
    )

    spending = calculate_spending(user_id, TransactionFilters())
    assert spending["total"] == Decimal("1000.00")
    assert spending["transaction_count"] == 1
    assert "Transfers" not in get_category_breakdown(user_id)
    # A plain ledger search is not a total, so it still sees everything.
    assert len(search_transactions(user_id, TransactionFilters())) == 2


def test_counts_as_spend_cannot_drift_from_transaction_type(client, account):
    """It is a generated column, so no write path can put the two out of step."""
    user_id = fresh_user(client, account)
    seed(user_id, [row("Swiggy", 1000, "Food and Dining")])
    with connect() as conn:
        conn.execute(
            "update transactions set transaction_type = 'transfer' where user_id = %s",
            (user_id,),
        )
        flag = conn.execute(
            "select counts_as_spend from transactions where user_id = %s", (user_id,)
        ).fetchone()
    assert flag["counts_as_spend"] is False
    assert dashboard_summary(user_id)["total_spending"] == 0


def test_uploads_are_linked_to_a_data_source(client, account):
    user_id = register(client, account).json()["id"]
    client.post(
        "/uploads/statements",
        files={"file": ("s.csv", "date,merchant,amount\n2026-08-04,Blinkit,777\n", "text/csv")},
    )
    with connect() as conn:
        linked = conn.execute(
            """
            select data_sources.kind, data_sources.label
            from transactions
            join data_sources on data_sources.id = transactions.data_source_id
            where transactions.user_id = %s and transactions.merchant = 'Blinkit'
            """,
            (user_id,),
        ).fetchone()
    assert linked is not None, "uploaded transaction was not linked to a data source"
    assert linked["kind"] == "upload_credit_card"
    assert linked["label"] == "s.csv"
