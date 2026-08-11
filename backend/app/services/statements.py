"""Statement-type semantics: what a row on a bank or credit-card statement means.

The same line can be opposite things depending on which document it sits on. A card
payment is a transfer on both statements; "PAYMENT RECEIVED" on a card statement is
the user paying their own bill, never income. Getting this wrong roughly doubles
reported spending, which is why classification lives here in one place.
"""

from app.services.intelligence import categorize

TRANSFER_KEYWORDS = [
    "credit card payment",
    "card payment",
    "cc payment",
    "payment received",
    "payment thank you",
    "own account",
    "self transfer",
    "autopay",
    "billdesk",
    "own a/c",
]
INCOME_KEYWORDS = ["salary", "sal credit", "interest earned", "interest credit", "dividend"]
FEE_KEYWORDS = [
    "annual fee",
    "late fee",
    "service charge",
    "convenience fee",
    "membership fee",
    "sms charge",
    "gst",
]
REFUND_KEYWORDS = ["refund", "reversal", "chargeback", "cashback"]

TYPE_CATEGORY = {"transfer": "Transfers", "income": "Income", "fee": "Fees"}


def matches(text: str, keywords: list[str]) -> bool:
    return any(keyword in text for keyword in keywords)


def classify_bank_row(description: str, direction: str) -> str:
    """A bank statement has money in and out, and most of the out is not spending."""
    text = description.lower()
    if matches(text, TRANSFER_KEYWORDS):
        return "transfer"
    if direction == "credit":
        if matches(text, REFUND_KEYWORDS):
            return "refund"
        # Money arriving that is not a refund or an own-account move reads as income.
        return "income"
    if matches(text, FEE_KEYWORDS):
        return "fee"
    return "expense"


def classify_card_row(description: str, direction: str | None = None) -> tuple[str, str]:
    """Returns (transaction_type, direction) for one credit-card statement line."""
    text = description.lower()
    if matches(text, TRANSFER_KEYWORDS):
        return "transfer", "credit"
    if direction == "credit" or matches(text, REFUND_KEYWORDS):
        return "refund", "credit"
    if matches(text, FEE_KEYWORDS):
        return "fee", "debit"
    return "expense", "debit"


def category_for(transaction_type: str, merchant: str, raw: str) -> str:
    return TYPE_CATEGORY.get(transaction_type, categorize(merchant, raw))


def apply_card_semantics(rows: list[dict]) -> list[dict]:
    for row in rows:
        transaction_type, direction = classify_card_row(row["merchant_raw"], row.get("direction"))
        row["transaction_type"] = transaction_type
        row["direction"] = direction
        row["category"] = category_for(transaction_type, row["merchant"], row["merchant_raw"])
    return rows


def apply_bank_semantics(rows: list[dict]) -> list[dict]:
    """For bank rows whose direction is not already known (PDF lines).

    Direction is inferred from the classification: refunds and income arrive, all
    else leaves. A CSV with debit/credit columns never comes through here.
    """
    for row in rows:
        direction = row.get("direction", "debit")
        transaction_type = classify_bank_row(row["merchant_raw"], direction)
        if transaction_type in ("refund", "income"):
            direction = "credit"
        row["transaction_type"] = transaction_type
        row["direction"] = direction
        row["category"] = category_for(transaction_type, row["merchant"], row["merchant_raw"])
    return rows


def detect_statement_type(text: str) -> str:
    """Best-effort guess for documents arriving without the user saying which kind.

    Used for Gmail attachments only; direct uploads carry an explicit type.
    """
    lowered = text.lower()
    card_signals = ("minimum amount due", "credit limit", "total amount due", "statement of card")
    bank_signals = ("withdrawal", "deposit", "closing balance", "opening balance", "neft", "imps")
    card_score = sum(signal in lowered for signal in card_signals)
    bank_score = sum(signal in lowered for signal in bank_signals)
    return "bank" if bank_score > card_score else "credit_card"
