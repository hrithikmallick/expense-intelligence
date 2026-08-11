"""Gmail sync, with the Google HTTP layer faked at the module boundary.

The live consent flow and real mailbox reads cannot run in tests; everything from
the token exchange inward is covered here against realistic Gmail API payloads.
"""

import base64
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.google import sync as sync_module
from app.google.sync import classify_email, extract_debit_alert
from tests.conftest import register, requires_db
from tests.test_uploads import build_pdf

ALERT_BODY = (
    "Dear Customer, Rs. 1,240.00 has been debited from your account "
    "at SWIGGY INSTAMART on 12-08-2026. Ref 998877."
)


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def gmail_message(message_id, subject, body, sender="HDFC Bank <alerts@hdfcbank.net>",
                  attachments=None):
    parts = [{"mimeType": "text/plain", "body": {"data": b64(body)}, "parts": []}]
    for filename, attachment_id in attachments or []:
        parts.append(
            {"mimeType": "application/pdf", "filename": filename,
             "body": {"attachmentId": attachment_id}, "parts": []}
        )
    return {
        "id": message_id,
        "threadId": f"t-{message_id}",
        "internalDate": str(int(datetime(2026, 8, 12, tzinfo=UTC).timestamp() * 1000)),
        "payload": {
            "headers": [
                {"name": "From", "value": sender},
                {"name": "Subject", "value": subject},
            ],
            "mimeType": "multipart/mixed",
            "body": {},
            "parts": parts,
        },
    }


class FakeGmail:
    """Stands in for the four HTTP functions the sync module calls."""

    def __init__(self, messages, attachments=None):
        self.messages = {m["id"]: m for m in messages}
        self.attachments = attachments or {}

    def install(self, monkeypatch):
        monkeypatch.setattr(sync_module, "fetch_access_token", lambda _t: "access-1")
        monkeypatch.setattr(
            sync_module, "list_message_ids", lambda _t, _q, _m: list(self.messages)
        )
        monkeypatch.setattr(
            sync_module, "fetch_message", lambda _t, message_id: self.messages[message_id]
        )
        monkeypatch.setattr(
            sync_module,
            "fetch_attachment",
            lambda _t, _m, attachment_id: self.attachments.get(attachment_id, b""),
        )


def connect_mailbox(client, monkeypatch, address="inbox@gmail.com"):
    monkeypatch.setattr(
        "app.main.gmail_exchange_code",
        lambda _c: ("refresh-1", address, datetime(2026, 8, 10, tzinfo=UTC)),
    )
    client.cookies.set("gmail_oauth_state", "s1")
    client.get("/gmail/callback?code=abc&state=s1", follow_redirects=False)
    return client.get("/gmail/accounts").json()[0]


# --- unit: extraction and classification --------------------------------------


def test_debit_alert_becomes_one_expense_row():
    row = extract_debit_alert(ALERT_BODY, datetime(2026, 8, 12, tzinfo=UTC).date(), "inbox")
    assert row is not None
    assert str(row["amount"]) == "1240.00"
    assert row["merchant"] == "Swiggy"
    assert row["transaction_type"] == "expense"
    assert row["transaction_date"].isoformat() == "2026-08-12"
    assert row["confidence"] == "0.55"


def test_icici_debit_card_purchase_alert_imports_info_merchant():
    body = (
        "A purchase of Rs. 2.00 has been made using your Debit Card linked to "
        "ICICI Bank Account XX947 on 10-Aug-26. Info: VSI*GOOGLE CLOU. "
        "The Available Balance in your account is Rs. 168.47."
    )
    row = extract_debit_alert(body, datetime(2026, 8, 12, tzinfo=UTC).date(), "inbox")
    assert row is not None
    assert str(row["amount"]) == "2.00"
    assert row["merchant_raw"] == "VSI*GOOGLE CLOU"
    assert row["transaction_date"].isoformat() == "2026-08-10"


def test_icici_credit_card_transaction_alert_imports_info_merchant():
    body = (
        "Your ICICI Bank Credit Card XX8019 has been used for a transaction of "
        "INR 320.70 on Aug 04, 2026 at 09:29:48. Info: ZOMATO CYBS. "
        "The Available Credit Limit on your card is INR 35941.73"
    )
    row = extract_debit_alert(body, datetime(2026, 8, 12, tzinfo=UTC).date(), "inbox")
    assert row is not None
    assert str(row["amount"]) == "320.70"
    assert row["merchant_raw"] == "ZOMATO CYBS"
    assert row["category"] == "Food and Dining"
    assert row["transaction_date"].isoformat() == "2026-08-04"


def test_sbi_debit_card_html_text_imports_terminal_owner():
    body = (
        "Transaction Alert Message Aug 10, 2026, 13:01 Dear Valued SBI Debit Card Holder, "
        "The below transaction has been done using your SBI debit card. Description Value "
        "Terminal Owner Name GOOGLECLOUD Terminal Id 78004100 Date & Time "
        "Aug 10, 2026, 13:01 Transaction Number 797873 Amount (INR) 2.00 "
        "Last 4 Digit of Card X4774 Transaction Type PURCHASE"
    )
    row = extract_debit_alert(body, datetime(2026, 8, 12, tzinfo=UTC).date(), "inbox")
    assert row is not None
    assert row["merchant_raw"] == "GOOGLECLOUD"
    assert str(row["amount"]) == "2.00"
    assert row["transaction_date"].isoformat() == "2026-08-10"


def test_credited_alerts_are_deliberately_ignored():
    """Ambiguous between income, refund, and self-transfer: inventing a type
    would corrupt totals."""
    body = "Rs. 5,000.00 has been credited to your account at ACME on 12-08-2026"
    assert extract_debit_alert(body, None, "inbox") is None


def test_an_alert_without_a_recognisable_merchant_produces_nothing():
    body = "Rs. 1,240.00 has been debited from your account. Ref 998877."
    assert extract_debit_alert(body, None, "inbox") is None


def test_marketing_mail_with_an_amount_produces_nothing():
    body = "Get a loan of Rs. 50,000 today!"
    assert extract_debit_alert(body, None, "inbox") is None


@pytest.mark.parametrize(
    ("subject", "body", "expected"),
    [
        ("Your August statement is ready", "", "statement"),
        ("Alert: transaction on your card", "Rs 100 debited", "transaction_alert"),
        ("Your bill is due soon", "", "bill"),
        ("Refund processed", "", "refund"),
        ("Your order receipt", "", "receipt"),
        ("Weekend sale!", "big discounts", "other"),
    ],
)
def test_email_classification(subject, body, expected):
    assert classify_email(subject, body) == expected


# --- sync end to end -----------------------------------------------------------


@requires_db
def test_sync_imports_a_debit_alert(client: TestClient, account, monkeypatch):
    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)
    FakeGmail([gmail_message("m1", "Transaction alert", ALERT_BODY)]).install(monkeypatch)

    result = client.post(f"/gmail/accounts/{mailbox['id']}/sync").json()

    assert result["messages_found"] == 1
    assert result["messages_new"] == 1
    assert result["transactions_imported"] == 1
    merchants = [t["merchant"] for t in client.get("/transactions").json()]
    assert "Swiggy" in merchants


@requires_db
def test_syncing_twice_does_not_duplicate(client: TestClient, account, monkeypatch):
    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)
    FakeGmail([gmail_message("m1", "Transaction alert", ALERT_BODY)]).install(monkeypatch)

    client.post(f"/gmail/accounts/{mailbox['id']}/sync")
    total_before = client.get("/dashboard/summary").json()["total_spending"]
    second = client.post(f"/gmail/accounts/{mailbox['id']}/sync").json()

    assert second["messages_new"] == 0
    assert second["transactions_imported"] == 0
    assert client.get("/dashboard/summary").json()["total_spending"] == total_before


@requires_db
def test_a_pdf_statement_attachment_is_imported(client: TestClient, account, monkeypatch):
    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)
    statement = build_pdf(
        ["CARD STATEMENT Total Amount Due", "2026-08-02 SWIGGY INSTAMART 1450.00"]
    )
    FakeGmail(
        [gmail_message("m2", "Your statement is ready", "See attached.",
                       attachments=[("statement.pdf", "att1")])],
        attachments={"att1": statement},
    ).install(monkeypatch)

    result = client.post(f"/gmail/accounts/{mailbox['id']}/sync").json()

    assert result["transactions_imported"] == 1
    rows = client.get("/transactions").json()
    assert any(t["merchant"] == "Swiggy" and t["amount"] == "1450.00" for t in rows)


@requires_db
def test_sync_records_messages_even_when_nothing_imports(
    client: TestClient, account, monkeypatch
):
    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)
    FakeGmail([gmail_message("m3", "Weekend sale!", "discounts!")]).install(monkeypatch)

    result = client.post(f"/gmail/accounts/{mailbox['id']}/sync").json()

    assert result["messages_new"] == 1
    assert result["transactions_imported"] == 0
    stored = client.get("/gmail/messages").json()
    assert stored[0]["classification"] == "other"


@requires_db
def test_sync_updates_last_synced_at(client: TestClient, account, monkeypatch):
    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)
    assert mailbox["last_synced_at"] is None
    FakeGmail([]).install(monkeypatch)

    client.post(f"/gmail/accounts/{mailbox['id']}/sync")

    refreshed = client.get("/gmail/accounts").json()[0]
    assert refreshed["last_synced_at"] is not None


@requires_db
def test_sync_writes_an_ingestion_job(client: TestClient, account, monkeypatch):
    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)
    FakeGmail([gmail_message("m1", "Transaction alert", ALERT_BODY)]).install(monkeypatch)

    client.post(f"/gmail/accounts/{mailbox['id']}/sync")

    job = client.get("/ingestion-jobs").json()[0]
    assert job["source_type"] == "gmail"
    assert job["status"] == "completed"
    assert job["records_imported"] == 1


@requires_db
def test_one_user_cannot_sync_anothers_mailbox(client: TestClient, account, monkeypatch):
    from app.main import app

    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)

    with TestClient(app) as attacker:
        register(attacker, {**account, "email": f"sync-{account['email']}"})
        assert attacker.post(f"/gmail/accounts/{mailbox['id']}/sync").status_code == 404


@requires_db
def test_an_expired_token_is_a_clear_reconnect_message(
    client: TestClient, account, monkeypatch
):
    from fastapi import HTTPException

    register(client, account)
    mailbox = connect_mailbox(client, monkeypatch)

    def expired(_token):
        raise HTTPException(status_code=400, detail="Gmail access has expired. Reconnect.")

    monkeypatch.setattr(sync_module, "fetch_access_token", expired)
    response = client.post(f"/gmail/accounts/{mailbox['id']}/sync")
    assert response.status_code == 400
    assert "Reconnect" in response.json()["detail"]


@requires_db
def test_alert_transactions_carry_a_gmail_data_source(
    client: TestClient, account, monkeypatch
):
    from app.db import connect

    user_id = register(client, account).json()["id"]
    mailbox = connect_mailbox(client, monkeypatch)
    FakeGmail([gmail_message("m1", "Transaction alert", ALERT_BODY)]).install(monkeypatch)

    client.post(f"/gmail/accounts/{mailbox['id']}/sync")

    with connect() as conn:
        linked = conn.execute(
            """
            select data_sources.kind from transactions
            join data_sources on data_sources.id = transactions.data_source_id
            where transactions.user_id = %s and transactions.merchant = 'Swiggy'
            """,
            (user_id,),
        ).fetchone()
    assert linked["kind"] == "gmail"
