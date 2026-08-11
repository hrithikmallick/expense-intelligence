"""Bank vs credit-card statement semantics.

The same words mean opposite things on the two documents. Getting this wrong is the
double-counting trap: a card bill paid from a bank account would otherwise count the
whole bill as fresh spending.
"""

from decimal import Decimal

import pytest

from app.db import connect
from app.services.parsing import parse_bank_csv
from app.services.statements import (
    apply_card_semantics,
    classify_bank_row,
    classify_card_row,
    detect_statement_type,
)
from tests.conftest import register, requires_db

BANK_CSV = (
    "date,narration,debit,credit\n"
    "2026-08-01,SWIGGY INSTAMART,1240.00,\n"
    "2026-08-02,SALARY ACME CORP,,90000.00\n"
    "2026-08-03,HDFC CREDIT CARD PAYMENT,48300.00,\n"
    "2026-08-04,AMAZON REFUND REVERSAL,,2500.00\n"
    "2026-08-05,SMS CHARGE GST,25.00,\n"
)

CARD_CSV = (
    "date,merchant,amount\n"
    "2026-08-06,ZOMATO ONLINE,890.00\n"
    "2026-08-02,PAYMENT RECEIVED THANK YOU,48300.00\n"
    "2026-08-03,AMAZON REFUND,2500.00\n"
)


# --- classification units -----------------------------------------------------


@pytest.mark.parametrize(
    ("description", "direction", "expected"),
    [
        ("SWIGGY INSTAMART", "debit", "expense"),
        ("HDFC CREDIT CARD PAYMENT", "debit", "transfer"),
        ("NEFT SELF TRANSFER OWN ACCOUNT", "debit", "transfer"),
        ("SALARY ACME CORP", "credit", "income"),
        ("INTEREST CREDIT", "credit", "income"),
        ("AMAZON REFUND REVERSAL", "credit", "refund"),
        ("SMS CHARGE GST", "debit", "fee"),
        ("RENT PAYMENT", "debit", "expense"),
        ("UNKNOWN INWARD REMITTANCE", "credit", "income"),
    ],
)
def test_bank_rows_classify_by_description_and_direction(description, direction, expected):
    assert classify_bank_row(description, direction) == expected


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("SWIGGY INSTAMART", ("expense", "debit")),
        ("PAYMENT RECEIVED THANK YOU", ("transfer", "credit")),
        ("AMAZON REFUND", ("refund", "credit")),
        ("ANNUAL FEE", ("fee", "debit")),
    ],
)
def test_card_rows_classify_by_description(description, expected):
    assert classify_card_row(description) == expected


def test_payment_received_on_a_card_is_never_income():
    """It is the user paying their own bill."""
    transaction_type, _ = classify_card_row("PAYMENT RECEIVED, THANK YOU")
    assert transaction_type == "transfer"


def test_statement_type_detection():
    assert detect_statement_type("Total Amount Due ... Minimum Amount Due ... Credit Limit") == (
        "credit_card"
    )
    assert detect_statement_type("Withdrawal Deposit Closing Balance NEFT") == "bank"
    assert detect_statement_type("nothing recognisable") == "credit_card"


def test_card_credit_direction_becomes_refund():
    rows = apply_card_semantics(
        [
            {
                "merchant_raw": "FLIPKART INTERNET PR,BENGALURU",
                "merchant": "Flipkart",
                "category": "Shopping",
                "direction": "credit",
            }
        ]
    )
    assert rows[0]["transaction_type"] == "refund"
    assert rows[0]["direction"] == "credit"


# --- bank CSV parser ----------------------------------------------------------


def test_bank_csv_reads_both_directions():
    rows, skipped = parse_bank_csv(BANK_CSV, "bank.csv")
    assert skipped == 0
    by_merchant = {row["merchant_raw"]: row for row in rows}
    assert by_merchant["SWIGGY INSTAMART"]["direction"] == "debit"
    assert by_merchant["SWIGGY INSTAMART"]["transaction_type"] == "expense"
    assert by_merchant["SALARY ACME CORP"]["direction"] == "credit"
    assert by_merchant["SALARY ACME CORP"]["transaction_type"] == "income"
    assert by_merchant["HDFC CREDIT CARD PAYMENT"]["transaction_type"] == "transfer"
    assert by_merchant["AMAZON REFUND REVERSAL"]["transaction_type"] == "refund"
    assert by_merchant["SMS CHARGE GST"]["transaction_type"] == "fee"


def test_bank_csv_skips_bad_rows_and_counts_them():
    """One malformed line must not cost the other 500 their import."""
    content = BANK_CSV + "not-a-date,BROKEN ROW,10.00,\n2026-08-06,NO AMOUNT ROW,,\n"
    rows, skipped = parse_bank_csv(content, "bank.csv")
    assert len(rows) == 5
    assert skipped == 2


def test_bank_csv_non_expense_rows_get_type_categories():
    rows, _ = parse_bank_csv(BANK_CSV, "bank.csv")
    by_merchant = {row["merchant_raw"]: row["category"] for row in rows}
    assert by_merchant["HDFC CREDIT CARD PAYMENT"] == "Transfers"
    assert by_merchant["SALARY ACME CORP"] == "Income"
    assert by_merchant["SMS CHARGE GST"] == "Fees"


# --- end to end through the upload endpoint -----------------------------------


def clean_user(client, account):
    user_id = register(client, account).json()["id"]
    with connect() as conn:
        conn.execute("delete from transactions where user_id = %s", (user_id,))
    return user_id


@requires_db
def test_bank_statement_upload_counts_only_real_spending(client, account):
    clean_user(client, account)
    response = client.post(
        "/uploads/statements",
        data={"statement_type": "bank"},
        files={"file": ("bank.csv", BANK_CSV, "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["records_imported"] == 5

    summary = client.get("/dashboard/summary").json()
    # Spending is Swiggy 1240 + fee 25. Salary, card payment, and refund stay out.
    assert Decimal(summary["total_spending"]) == Decimal("1265.00")
    assert summary["excluded_transfer_count"] == 3


@requires_db
def test_card_statement_upload_excludes_the_bill_payment(client, account):
    clean_user(client, account)
    response = client.post(
        "/uploads/statements",
        data={"statement_type": "credit_card"},
        files={"file": ("card.csv", CARD_CSV, "text/csv")},
    )
    assert response.status_code == 200

    summary = client.get("/dashboard/summary").json()
    # Only the Zomato purchase is spending; PAYMENT RECEIVED and the refund are not.
    assert Decimal(summary["total_spending"]) == Decimal("890.00")


@requires_db
def test_both_sides_of_a_card_bill_never_double_count(client, account):
    """The same bill payment appears on both statements. Neither may count it."""
    clean_user(client, account)
    client.post(
        "/uploads/statements",
        data={"statement_type": "bank"},
        files={"file": ("bank.csv", BANK_CSV, "text/csv")},
    )
    client.post(
        "/uploads/statements",
        data={"statement_type": "credit_card"},
        files={"file": ("card.csv", CARD_CSV, "text/csv")},
    )
    summary = client.get("/dashboard/summary").json()
    # Bank spending 1265 + card Zomato 890. The 48,300 bill payment appears on both
    # statements and contributes nothing to spending.
    assert Decimal(summary["total_spending"]) == Decimal("2155.00")


@requires_db
def test_an_identical_purchase_on_two_statements_counts_once(client, account):
    """Rule A via the exact-match key: same merchant, date, and amount from two
    different uploads is one financial event, not two."""
    clean_user(client, account)
    client.post(
        "/uploads/statements",
        data={"statement_type": "bank"},
        files={"file": ("bank.csv", BANK_CSV, "text/csv")},
    )
    duplicate = "date,merchant,amount\n2026-08-01,SWIGGY INSTAMART,1240.00\n"
    client.post(
        "/uploads/statements",
        data={"statement_type": "credit_card"},
        files={"file": ("card2.csv", duplicate, "text/csv")},
    )
    summary = client.get("/dashboard/summary").json()
    assert Decimal(summary["total_spending"]) == Decimal("1265.00")


@requires_db
def test_partial_import_is_reported_not_hidden(client, account):
    clean_user(client, account)
    content = BANK_CSV + "not-a-date,BROKEN,10.00,\n"
    response = client.post(
        "/uploads/statements",
        data={"statement_type": "bank"},
        files={"file": ("bank.csv", content, "text/csv")},
    )
    payload = response.json()
    assert payload["records_skipped"] == 1
    assert payload["job"]["status"] == "partial"
    assert payload["job"]["records_found"] == 6


@requires_db
def test_invalid_statement_type_is_rejected(client, account):
    register(client, account)
    response = client.post(
        "/uploads/statements",
        data={"statement_type": "mystery"},
        files={"file": ("x.csv", "date,merchant,amount\n", "text/csv")},
    )
    assert response.status_code == 400


@requires_db
def test_omitting_statement_type_still_works_as_credit_card(client, account):
    """Backward compatibility: every pre-existing caller sent no type."""
    clean_user(client, account)
    response = client.post(
        "/uploads/statements",
        files={"file": ("card.csv", CARD_CSV, "text/csv")},
    )
    assert response.status_code == 200
    summary = client.get("/dashboard/summary").json()
    assert Decimal(summary["total_spending"]) == Decimal("890.00")
