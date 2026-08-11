import csv
import io
from datetime import date, datetime

from fastapi import HTTPException

from app.services.intelligence import categorize, normalize_merchant, parse_amount
from app.services.statements import category_for, classify_bank_row

DESCRIPTION_COLUMNS = ("merchant", "description", "narration", "particulars", "details")
DATE_COLUMNS = ("date", "transaction_date", "transaction date", "value date", "txn date")
DEBIT_COLUMNS = ("debit", "withdrawal", "withdrawal amt", "debit amount", "dr")
CREDIT_COLUMNS = ("credit", "deposit", "deposit amt", "credit amount", "cr")


def first_value(data: dict, columns: tuple[str, ...]) -> str:
    return next((data[column].strip() for column in columns if data.get(column, "").strip()), "")


def parse_date(value: str) -> date:
    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d-%m-%y",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d %b %Y",
        "%d-%b-%y",
        "%d-%b-%Y",
        "%b %d, %Y",
    ):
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


def parse_bank_csv(content: str, source: str) -> tuple[list[dict], int]:
    """Reads a bank statement CSV with separate debit and credit columns.

    Returns (rows, skipped). Unlike the card parser, one bad row does not abort the
    import: a real bank export routinely carries a malformed opening-balance or
    summary line, and losing 500 good rows to one of them helps nobody. Skipped rows
    are counted so the ingestion job can report a partial import instead of a clean
    success.
    """
    rows: list[dict] = []
    skipped = 0
    for row in csv.DictReader(io.StringIO(content)):
        data = {k.lower().strip(): (v or "") for k, v in row.items() if k}
        raw = first_value(data, DESCRIPTION_COLUMNS)
        txn_date = first_value(data, DATE_COLUMNS)
        debit = first_value(data, DEBIT_COLUMNS)
        credit = first_value(data, CREDIT_COLUMNS)
        if not raw or not txn_date or not (debit or credit):
            skipped += bool(raw or txn_date or debit or credit)
            continue
        direction = "debit" if debit else "credit"
        try:
            amount = parse_amount(debit or credit)
            parsed_date = parse_date(txn_date)
        except HTTPException:
            skipped += 1
            continue
        merchant = normalize_merchant(raw)
        transaction_type = classify_bank_row(raw, direction)
        rows.append(
            {
                "transaction_date": parsed_date,
                "merchant_raw": raw,
                "merchant": merchant,
                "amount": amount,
                "category": category_for(transaction_type, merchant, raw),
                "source": source,
                "confidence": "0.78",
                "direction": direction,
                "transaction_type": transaction_type,
                "description": raw,
            }
        )
    return rows, skipped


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
