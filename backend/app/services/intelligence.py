import re
from datetime import date
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException

CATEGORY_RULES = {
    "Food and Dining": ["swiggy", "zomato", "restaurant", "cafe", "food"],
    "Shopping": ["amazon", "amzn", "flipkart", "myntra"],
    "Subscriptions": ["netflix", "spotify", "prime", "google", "apple", "adobe"],
    "Utilities": ["electricity", "bescom", "bses", "airtel", "jio", "water"],
    "Travel": ["uber", "ola", "makemytrip", "indigo", "irctc"],
    "Healthcare": ["pharmacy", "apollo", "hospital", "clinic"],
}


def normalize_merchant(value: str) -> str:
    """Keeps statement-specific merchant names stable for grouping."""
    cleaned = re.sub(r"[^a-zA-Z0-9 ]+", " ", value).strip()
    lowered = cleaned.lower()
    aliases = {"amzn": "Amazon", "amazon": "Amazon", "swiggy": "Swiggy", "netflix": "Netflix"}
    return next(
        (name for key, name in aliases.items() if key in lowered),
        cleaned.title() or "Unknown",
    )


def categorize(merchant: str, raw: str = "") -> str:
    text = f"{merchant} {raw}".lower()
    return next(
        (cat for cat, keys in CATEGORY_RULES.items() if any(k in text for k in keys)),
        "Uncategorized",
    )


def parse_amount(value: str) -> Decimal:
    try:
        return abs(Decimal(re.sub(r"[^0-9.\-]", "", value or "")))
    except (InvalidOperation, ValueError):
        raise HTTPException(status_code=400, detail=f"Invalid amount: {value}") from None


def duplicate_key(row: dict) -> tuple[str, date, Decimal]:
    return (
        row["merchant"].lower(),
        row["transaction_date"],
        Decimal(row["amount"]).quantize(Decimal("0.01")),
    )
