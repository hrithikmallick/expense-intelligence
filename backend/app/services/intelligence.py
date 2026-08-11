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


# One number, optionally wrapped in currency text. The leading group must contain no
# digits, which is what stops the '.' in "Rs." being read as a decimal point, and the
# trailing group must contain none either, so "1.240,50" is rejected rather than
# silently misread as 1.24050.
AMOUNT_RE = re.compile(r"[^\d\-]*(-?\d[\d,]*(?:\.\d+)?)[^\d]*")


def parse_amount(value: str) -> Decimal:
    """Reads the amount out of a statement cell.

    The sign is deliberately discarded: whether a line is money in or money out comes
    from the statement adapter, not from how the issuer happened to print it.
    """
    match = AMOUNT_RE.fullmatch((value or "").strip())
    if not match:
        raise HTTPException(status_code=400, detail=f"Invalid amount: {value}")
    try:
        return abs(Decimal(match.group(1).replace(",", "")))
    except (InvalidOperation, ValueError):
        raise HTTPException(status_code=400, detail=f"Invalid amount: {value}") from None


def duplicate_key(row: dict) -> tuple[str, date, Decimal]:
    return (
        row["merchant"].lower(),
        row["transaction_date"],
        Decimal(row["amount"]).quantize(Decimal("0.01")),
    )
