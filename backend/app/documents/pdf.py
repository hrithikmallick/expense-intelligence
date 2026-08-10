import re
from decimal import InvalidOperation
from io import BytesIO

import pdfplumber
from fastapi import HTTPException

from app.services.intelligence import categorize, normalize_merchant, parse_amount
from app.services.parsing import parse_date

LINE_RE = re.compile(
    r"(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{1,2}-\d{1,2})\s+"
    r"(?P<merchant>.+?)\s+"
    r"(?P<amount>-?(?:INR|Rs\.?|₹)?\s*[\d,]+(?:\.\d{1,2})?)$",
    re.IGNORECASE,
)


def parse_pdf_statement(content: bytes, source: str) -> list[dict]:
    """Extracts simple date-description-amount rows from a PDF statement."""
    rows = []
    for line in pdf_text(content).splitlines():
        match = LINE_RE.search(" ".join(line.split()))
        if not match:
            continue
        raw = match.group("merchant").strip()
        try:
            amount = parse_amount(match.group("amount"))
            txn_date = parse_date(match.group("date"))
        except (HTTPException, InvalidOperation, ValueError):
            continue
        merchant = normalize_merchant(raw)
        rows.append(
            {
                "transaction_date": txn_date,
                "merchant_raw": raw,
                "merchant": merchant,
                "amount": amount,
                "category": categorize(merchant, raw),
                "source": source,
                "confidence": "0.62",
            }
        )
    return rows


def pdf_text(content: bytes) -> str:
    """A damaged or password-protected file must read as a clear 400, not a 500."""
    try:
        with pdfplumber.open(BytesIO(content)) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="This PDF could not be read. It may be damaged or password protected.",
        ) from exc
