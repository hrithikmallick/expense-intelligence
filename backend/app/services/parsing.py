import csv
import io
from datetime import date, datetime

from fastapi import HTTPException

from app.services.intelligence import categorize, normalize_merchant, parse_amount


def parse_date(value: str) -> date:
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    raise HTTPException(status_code=400, detail=f"Invalid date: {value}")


def decode_csv(content: bytes) -> str:
    """A binary or mis-encoded upload must read as a clear 400, not a 500."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="This CSV could not be read. Save it as UTF-8 text and try again.",
        ) from exc


def parse_csv_statement(content: str, source: str) -> list[dict]:
    """Extracts the minimum normalized transaction fields from a CSV statement."""
    rows = []
    for row in csv.DictReader(io.StringIO(content)):
        data = {k.lower().strip(): v for k, v in row.items() if k}
        raw = data.get("merchant") or data.get("description") or data.get("narration")
        amount = data.get("amount") or data.get("debit") or data.get("withdrawal")
        txn_date = data.get("date") or data.get("transaction_date") or data.get("transaction date")
        if raw and amount and txn_date:
            merchant = normalize_merchant(raw)
            rows.append(
                {
                    "transaction_date": parse_date(txn_date),
                    "merchant_raw": raw,
                    "merchant": merchant,
                    "amount": parse_amount(amount),
                    "category": categorize(merchant, raw),
                    "source": source,
                    "confidence": "0.78",
                }
            )
    return rows
