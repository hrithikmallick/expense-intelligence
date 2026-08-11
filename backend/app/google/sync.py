"""Gmail finance sync: targeted search, alert extraction, statement attachments.

Deliberately bounded — a 90-day window and at most MAX_MESSAGES per run — so a sync
completes comfortably inside a request and Celery stays unnecessary for now. The
mailbox is never read wholesale: only messages matching the finance query are ever
fetched, per feature_usecase.md section 4.1.

Email content is untrusted input. Nothing in a message body is executed or given to
the agent as instructions; bodies are only pattern-matched for amounts and merchants,
and only the extracted fields are stored.
"""

import base64
import re
from contextlib import suppress
from datetime import UTC, datetime
from html.parser import HTMLParser

import requests
from fastapi import HTTPException

from app.config import google_client_config
from app.documents.pdf import parse_pdf_statement, pdf_text
from app.repositories import (
    add_ingestion_job,
    add_uploaded_document,
    complete_ingestion_job,
    connected_account_with_token,
    create_data_source,
    fail_ingestion_job,
    finish_email_message,
    insert_transactions,
    record_email_message,
    touch_account_sync,
    unseen_message_ids,
)
from app.security import decrypt_token
from app.services.intelligence import categorize, normalize_merchant, parse_amount
from app.services.parsing import parse_date
from app.services.statements import apply_bank_semantics, apply_card_semantics
from app.services.statements import detect_statement_type as detect_type

TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
MAX_MESSAGES = 25
TIMEOUT = 20

# Targeted search, not a mailbox crawl: finance-shaped subjects within 90 days.
FINANCE_QUERY = (
    "newer_than:90d "
    '(subject:(statement OR debited OR credited OR transaction OR invoice OR receipt '
    'OR "payment received" OR "amount due" OR "bill" OR refund))'
)

# One debit-alert shape: an amount near "debited", a merchant between at/to and "on".
ALERT_AMOUNT_RE = re.compile(r"(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d{1,2})?)", re.IGNORECASE)
ALERT_MERCHANT_RE = re.compile(
    r"\b(?:at|to)\s+(?:vpa\s+\S+\s+)?([A-Za-z][A-Za-z0-9 .&\-]{2,40}?)\s+on\b",
    re.IGNORECASE,
)
ALERT_INFO_RE = re.compile(r"\bInfo:\s*([A-Za-z0-9* .&/_-]{2,80}?)(?:\.|$)", re.IGNORECASE)
SBI_OWNER_RE = re.compile(
    r"Terminal Owner Name\s+([A-Za-z0-9* .&/_-]{2,80}?)\s+Terminal Id",
    re.IGNORECASE,
)
SBI_AMOUNT_RE = re.compile(r"Amount\s*\(INR\)\s*([\d,]+(?:\.\d{1,2})?)", re.IGNORECASE)
SBI_DATE_RE = re.compile(
    r"Date\s*&\s*Time\s+([A-Za-z]{3}\s+\d{1,2},\s+\d{4})",
    re.IGNORECASE,
)
ALERT_DATE_RE = re.compile(
    r"\bon\s+("
    r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|\d{1,2}-[A-Za-z]{3}-\d{2,4}"
    r"|[A-Za-z]{3}\s+\d{1,2},\s+\d{4}"
    r"|\d{4}-\d{2}-\d{2}"
    r")",
    re.IGNORECASE,
)


# --- Gmail HTTP ---------------------------------------------------------------


def fetch_access_token(encrypted_refresh_token: str) -> str:
    refresh = decrypt_token(encrypted_refresh_token)
    if not refresh:
        raise HTTPException(
            status_code=400, detail="Gmail access is no longer valid. Reconnect the mailbox."
        )
    client = google_client_config()["web"]
    response = requests.post(
        TOKEN_URL,
        data={
            "client_id": client["client_id"],
            "client_secret": client["client_secret"],
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        },
        timeout=TIMEOUT,
    )
    if response.status_code != 200:
        raise HTTPException(
            status_code=400, detail="Gmail access has expired. Reconnect the mailbox."
        )
    return response.json()["access_token"]


def gmail_get(access_token: str, path: str, params: dict | None = None) -> dict:
    response = requests.get(
        f"{GMAIL_API}/{path}",
        headers={"Authorization": f"Bearer {access_token}"},
        params=params,
        timeout=TIMEOUT,
    )
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Gmail did not respond. Try again shortly.")
    return response.json()


def list_message_ids(access_token: str, query: str, max_results: int) -> list[str]:
    payload = gmail_get(access_token, "messages", {"q": query, "maxResults": max_results})
    return [item["id"] for item in payload.get("messages", [])]


def fetch_message(access_token: str, message_id: str) -> dict:
    return gmail_get(access_token, f"messages/{message_id}", {"format": "full"})


def fetch_attachment(access_token: str, message_id: str, attachment_id: str) -> bytes:
    payload = gmail_get(access_token, f"messages/{message_id}/attachments/{attachment_id}")
    return decode_base64url(payload.get("data", ""))


# --- message reading ----------------------------------------------------------


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        self.skip = tag in {"script", "style"}

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self.skip = False

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        text = " ".join(data.split())
        if text:
            self.parts.append(text)


def decode_base64url(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)) if data else b""


def header(message: dict, name: str) -> str:
    headers = message.get("payload", {}).get("headers", [])
    return next((h["value"] for h in headers if h.get("name", "").lower() == name.lower()), "")


def message_text(message: dict) -> str:
    """Collects plain text and readable HTML body text; falls back to Gmail's snippet."""
    chunks: list[str] = []

    def walk(part: dict) -> None:
        if part.get("mimeType", "").startswith("text/plain"):
            data = part.get("body", {}).get("data", "")
            chunks.append(decode_base64url(data).decode(errors="ignore"))
        if part.get("mimeType", "") == "text/html":
            data = part.get("body", {}).get("data", "")
            parser = TextExtractor()
            parser.feed(decode_base64url(data).decode(errors="ignore"))
            chunks.append(" ".join(parser.parts))
        for child in part.get("parts", []):
            walk(child)

    walk(message.get("payload", {}))
    return "\n".join(chunks) or message.get("snippet", "")


def pdf_parts(message: dict) -> list[tuple[str, str]]:
    """Returns (filename, attachment_id) for every PDF attachment."""
    found: list[tuple[str, str]] = []

    def walk(part: dict) -> None:
        filename = part.get("filename", "")
        attachment_id = part.get("body", {}).get("attachmentId")
        if filename.lower().endswith(".pdf") and attachment_id:
            found.append((filename, attachment_id))
        for child in part.get("parts", []):
            walk(child)

    walk(message.get("payload", {}))
    return found


def received_at(message: dict) -> datetime | None:
    stamp = message.get("internalDate")
    return datetime.fromtimestamp(int(stamp) / 1000, tz=UTC) if stamp else None


def classify_email(subject: str, body: str) -> str:
    text = f"{subject} {body[:400]}".lower()
    if "statement" in text:
        return "statement"
    if "refund" in text or "reversal" in text:
        return "refund"
    if re.search(r"\bdebited\b|\bcredited\b|\bspent\b|\btransaction\b", text):
        return "transaction_alert"
    if "due" in text or "bill" in text:
        return "bill"
    if "receipt" in text or "invoice" in text or "order" in text:
        return "receipt"
    return "other"


def extract_debit_alert(body: str, fallback_date, source: str) -> dict | None:
    """Turns a bank debit-alert email into one raw transaction, or nothing.

    Only debit alerts become rows: a "credited" alert is ambiguous between income,
    refund, and self-transfer, and inventing a type would corrupt totals. If either
    the amount or the merchant cannot be found, no row is produced — a missing
    transaction is recoverable from a statement later; a wrong one pollutes totals.
    """
    text = body.lower()
    transaction_phrases = (
        "debited",
        "purchase of",
        "used for a transaction",
        "transaction has been done",
    )
    if not any(phrase in text for phrase in transaction_phrases):
        return None
    if "credited" in text and "used for a transaction" not in text:
        return None
    amount_match = SBI_AMOUNT_RE.search(body) or ALERT_AMOUNT_RE.search(body)
    merchant_match = (
        SBI_OWNER_RE.search(body)
        or ALERT_INFO_RE.search(body)
        or ALERT_MERCHANT_RE.search(body)
    )
    if not amount_match or not merchant_match:
        return None
    try:
        amount = parse_amount(amount_match.group(1))
    except HTTPException:
        return None
    date_match = SBI_DATE_RE.search(body) or ALERT_DATE_RE.search(body)
    txn_date = fallback_date
    if date_match:
        with suppress(HTTPException):
            txn_date = parse_date(date_match.group(1))
    raw = merchant_match.group(1).strip()
    merchant = normalize_merchant(raw)
    return {
        "transaction_date": txn_date,
        "merchant_raw": raw,
        "merchant": merchant,
        "amount": amount,
        "category": categorize(merchant, raw),
        "source": source,
        "confidence": "0.55",
        "direction": "debit",
        "transaction_type": "expense",
        "description": body[:200],
    }


# --- sync orchestration -------------------------------------------------------


def process_attachment(
    user_id: str,
    account: dict,
    access_token: str,
    message_id: str,
    filename: str,
    attachment_id: str,
) -> int:
    content = fetch_attachment(access_token, message_id, attachment_id)
    if not content:
        return 0
    try:
        text = pdf_text(content)
        rows = parse_pdf_statement(content, filename)
    except HTTPException:
        return 0  # An unreadable attachment fails quietly; the message is still recorded.
    if not rows:
        return 0
    statement_type = detect_type(text)
    rows = apply_bank_semantics(rows) if statement_type == "bank" else apply_card_semantics(rows)
    document = add_uploaded_document(user_id, filename, "application/pdf", "gmail")
    source = create_data_source(
        user_id,
        "gmail",
        f"{account['email']}: {filename}",
        document_id=document["id"],
        connected_account_id=account["id"],
    )
    return insert_transactions(user_id, rows, document["id"], source["id"])


def sync_gmail_account(user_id: str, account_id: str) -> dict:
    account = connected_account_with_token(account_id, user_id)
    if not account:
        raise HTTPException(status_code=404, detail="Gmail account not found")

    access_token = fetch_access_token(account["encrypted_refresh_token"])
    job_id = add_ingestion_job(user_id, account["email"], source_type="gmail")
    try:
        message_ids = list_message_ids(access_token, FINANCE_QUERY, MAX_MESSAGES)
        new_ids = unseen_message_ids(account_id, message_ids)

        alert_rows: list[dict] = []
        attachment_imports = 0
        processed = 0
        for message_id in new_ids:
            message = fetch_message(access_token, message_id)
            body = message_text(message)
            subject = header(message, "Subject")
            stamp = received_at(message)
            attachments = pdf_parts(message)
            email_row_id = record_email_message(
                user_id,
                account_id,
                message_id,
                message.get("threadId"),
                header(message, "From"),
                subject,
                stamp,
                classify_email(subject, body),
                bool(attachments),
            )
            if not email_row_id:
                continue
            processed += 1

            imported_here = 0
            alert = extract_debit_alert(
                body, stamp.date() if stamp else datetime.now(UTC).date(), account["email"]
            )
            if alert:
                alert_rows.append(alert)
                imported_here += 1
            for filename, attachment_id in attachments:
                from_attachment = process_attachment(
                    user_id, account, access_token, message_id, filename, attachment_id
                )
                imported_here += from_attachment
                attachment_imports += from_attachment
            finish_email_message(email_row_id, imported_here)

        alert_count = 0
        if alert_rows:
            source = create_data_source(
                user_id,
                "gmail",
                f"{account['email']}: alerts",
                connected_account_id=account_id,
            )
            alert_count = insert_transactions(
                user_id, alert_rows, None, source["id"]
            )

        touch_account_sync(account_id)
        total_imported = alert_count + attachment_imports
        job = complete_ingestion_job(
            job_id, user_id, total_imported, found=len(message_ids)
        )
    except HTTPException:
        fail_ingestion_job(job_id, user_id)
        raise
    return {
        "messages_found": len(message_ids),
        "messages_new": processed,
        "transactions_imported": total_imported,
        "job": job,
    }
