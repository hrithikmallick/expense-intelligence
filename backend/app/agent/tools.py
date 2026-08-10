from datetime import date
from decimal import Decimal

from app.tools.financial import (
    TransactionFilters,
    calculate_spending,
    find_subscriptions,
    get_category_breakdown,
    get_merchant_breakdown,
    search_transactions,
)


def transaction_tools(user_id: str) -> list:
    def calculate_spending_tool(
        category: str | None = None,
        merchant: str | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict:
        """Calculate verified spending using backend queries."""
        filters = TransactionFilters(
            category=category,
            merchant=merchant,
            min_amount=Decimal(str(min_amount)) if min_amount is not None else None,
            max_amount=Decimal(str(max_amount)) if max_amount is not None else None,
            date_from=date_from,
            date_to=date_to,
        )
        return calculate_spending(user_id, filters)

    def search_transactions_tool(
        category: str | None = None,
        merchant: str | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
    ) -> list[dict]:
        """Find verified transactions using safe filters."""
        return search_transactions(
            user_id,
            TransactionFilters(
                category=category,
                merchant=merchant,
                min_amount=Decimal(str(min_amount)) if min_amount is not None else None,
                max_amount=Decimal(str(max_amount)) if max_amount is not None else None,
            ),
        )

    def get_category_breakdown_tool() -> dict:
        """Return verified spending grouped by category."""
        return get_category_breakdown(user_id)

    def get_merchant_breakdown_tool() -> dict:
        """Return verified spending grouped by merchant."""
        return get_merchant_breakdown(user_id)

    return [
        calculate_spending_tool,
        search_transactions_tool,
        get_category_breakdown_tool,
        get_merchant_breakdown_tool,
    ]


def subscription_tools(user_id: str) -> list:
    def find_subscriptions_tool() -> list[dict]:
        """Return recurring payments detected from verified transactions."""
        return find_subscriptions(user_id)

    return [find_subscriptions_tool]
