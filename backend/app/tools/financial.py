from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from app.db import connect
from app.repositories import subscriptions, totals


class TransactionFilters(BaseModel):
    category: str | None = None
    merchant: str | None = None
    min_amount: Decimal | None = Field(default=None, ge=0)
    max_amount: Decimal | None = Field(default=None, ge=0)
    date_from: date | None = None
    date_to: date | None = None


def category_value(category: str) -> str:
    aliases = {
        "food": "Food and Dining",
        "dining": "Food and Dining",
        "subscription": "Subscriptions",
        "subscriptions": "Subscriptions",
    }
    return aliases.get(category.strip().lower(), category)


def filter_sql(filters: TransactionFilters) -> tuple[str, list]:
    """Builds safe WHERE clauses; values always stay parameterized."""
    clauses = ["user_id = %s", "not is_duplicate"]
    params: list = []
    if filters.category:
        clauses.append("lower(category) = lower(%s)")
        params.append(category_value(filters.category))
    if filters.merchant:
        clauses.append("merchant ilike %s")
        params.append(f"%{filters.merchant}%")
    if filters.min_amount is not None:
        clauses.append("amount >= %s")
        params.append(filters.min_amount)
    if filters.max_amount is not None:
        clauses.append("amount <= %s")
        params.append(filters.max_amount)
    if filters.date_from:
        clauses.append("transaction_date >= %s")
        params.append(filters.date_from)
    if filters.date_to:
        clauses.append("transaction_date <= %s")
        params.append(filters.date_to)
    return " and ".join(clauses), params


def search_transactions(user_id: str, filters: TransactionFilters) -> list[dict]:
    where, params = filter_sql(filters)
    with connect() as conn:
        return list(
            conn.execute(
                f"select * from transactions where {where} order by transaction_date desc",
                [user_id, *params],
            )
        )


def calculate_spending(user_id: str, filters: TransactionFilters) -> dict:
    rows = search_transactions(user_id, filters)
    return {"total": sum(row["amount"] for row in rows), "transaction_count": len(rows)}


def get_category_breakdown(user_id: str, filters: TransactionFilters | None = None) -> dict:
    return totals(search_transactions(user_id, filters or TransactionFilters()), "category")


def get_merchant_breakdown(user_id: str, filters: TransactionFilters | None = None) -> dict:
    return totals(search_transactions(user_id, filters or TransactionFilters()), "merchant")


def find_subscriptions(user_id: str) -> list[dict]:
    return subscriptions(user_id)
