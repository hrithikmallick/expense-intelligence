"""Coverage for CSV statement reading.

parse_csv_statement is the path a user's uploaded file takes before it becomes money
on the dashboard. Nothing tested it before.
"""

from datetime import date

import pytest
from fastapi import HTTPException

from app.services.parsing import decode_csv, parse_csv_statement, parse_date

HEADER = "date,merchant,amount\n"


def parse(body: str, source: str = "statement.csv"):
    return parse_csv_statement(body, source)


# --- parse_date ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-08-12", date(2026, 8, 12)),
        ("12-08-2026", date(2026, 8, 12)),
        ("12/08/2026", date(2026, 8, 12)),
        ("12 Aug 2026", date(2026, 8, 12)),
        ("  2026-08-12  ", date(2026, 8, 12)),
    ],
)
def test_supported_date_formats(raw, expected):
    assert parse_date(raw) == expected


def test_slashed_dates_are_read_day_first():
    """03/04/2026 is 3 April here, not 4 March. A US-formatted statement will be
    misread, and nothing currently detects that."""
    assert parse_date("03/04/2026") == date(2026, 4, 3)


def test_a_day_first_impossible_date_falls_back_to_month_first():
    assert parse_date("01/13/2026") == date(2026, 1, 13)


@pytest.mark.parametrize("raw", ["", "not a date", "2026-13-45", "32/01/2026"])
def test_unparseable_dates_raise_a_clear_400(raw):
    with pytest.raises(HTTPException) as caught:
        parse_date(raw)
    assert caught.value.status_code == 400
    assert "Invalid date" in caught.value.detail


# --- decode_csv ---------------------------------------------------------------


def test_utf8_bom_is_stripped():
    assert decode_csv(b"\xef\xbb\xbfdate,merchant,amount").startswith("date")


def test_binary_content_is_a_clear_400():
    with pytest.raises(HTTPException) as caught:
        decode_csv(b"\xff\xfe\x00\x01")
    assert caught.value.status_code == 400


# --- parse_csv_statement ------------------------------------------------------


def test_a_simple_statement_is_read():
    rows = parse(HEADER + "2026-08-12,SWIGGY INSTAMART,1240.00\n")
    assert len(rows) == 1
    assert rows[0]["transaction_date"] == date(2026, 8, 12)
    assert rows[0]["merchant_raw"] == "SWIGGY INSTAMART"
    assert rows[0]["merchant"] == "Swiggy"
    assert str(rows[0]["amount"]) == "1240.00"
    assert rows[0]["category"] == "Food and Dining"
    assert rows[0]["source"] == "statement.csv"


@pytest.mark.parametrize(
    "header",
    [
        "date,merchant,amount",
        "date,description,amount",
        "date,narration,amount",
        "transaction_date,merchant,amount",
        "transaction date,merchant,amount",
        "date,merchant,debit",
        "date,merchant,withdrawal",
    ],
)
def test_alternative_column_names_are_accepted(header):
    rows = parse(f"{header}\n2026-08-12,SWIGGY,1240.00\n")
    assert len(rows) == 1


def test_header_case_and_spacing_are_ignored():
    rows = parse("  DATE , Merchant ,  AMOUNT \n2026-08-12,SWIGGY,1240\n")
    assert len(rows) == 1


def test_multiple_rows_keep_their_order():
    rows = parse(
        HEADER
        + "2026-08-12,SWIGGY,1240\n"
        + "2026-08-13,AMZN Mktp IN,2399.50\n"
        + "2026-08-14,NETFLIX.COM,649\n"
    )
    assert [row["merchant"] for row in rows] == ["Swiggy", "Amazon", "Netflix"]


def test_rows_missing_a_required_field_are_dropped_silently():
    """Known gap: skipped rows are not counted or reported.

    ingestion_jobs.records_skipped exists for exactly this and is never set, so a
    half-readable statement reports a clean success.
    """
    rows = parse(
        HEADER
        + "2026-08-12,SWIGGY,1240\n"
        + "2026-08-13,,2399.50\n"
        + "2026-08-14,NETFLIX,\n"
        + ",AMAZON,500\n"
    )
    assert len(rows) == 1


def test_an_empty_statement_yields_no_rows():
    assert parse(HEADER) == []
    assert parse("") == []


def test_a_statement_with_no_recognised_columns_yields_no_rows():
    assert parse("foo,bar,baz\n1,2,3\n") == []


def test_one_bad_date_aborts_the_whole_import():
    """Known gap, and it contradicts feature_usecase.md section 5.

    A single malformed row in a 500-row statement raises, so nothing is imported.
    The 'partial' job status exists for this case and is never used.
    """
    with pytest.raises(HTTPException) as caught:
        parse(HEADER + "2026-08-12,SWIGGY,1240\nnot-a-date,AMAZON,500\n")
    assert caught.value.status_code == 400


def test_one_bad_amount_aborts_the_whole_import():
    with pytest.raises(HTTPException) as caught:
        parse(HEADER + "2026-08-12,SWIGGY,1240\n2026-08-13,AMAZON,N/A\n")
    assert caught.value.status_code == 400


def test_currency_formatting_in_the_amount_column_is_handled():
    rows = parse(
        HEADER
        + '2026-08-12,SWIGGY,"Rs. 1,240.50"\n'
        + '2026-08-13,AMAZON,"INR 2,399"\n'
    )
    assert [str(row["amount"]) for row in rows] == ["1240.50", "2399"]


def test_quoted_merchant_names_with_commas_survive():
    rows = parse(HEADER + '2026-08-12,"SWIGGY, BANGALORE",1240\n')
    assert rows[0]["merchant_raw"] == "SWIGGY, BANGALORE"


def test_every_row_carries_the_fields_the_importer_needs():
    rows = parse(HEADER + "2026-08-12,SWIGGY,1240\n")
    assert set(rows[0]) >= {
        "transaction_date",
        "merchant_raw",
        "merchant",
        "amount",
        "category",
        "source",
        "confidence",
    }


def test_confidence_is_a_constant_not_a_measurement():
    """Known gap: every CSV row gets 0.78 regardless of how clean it was.

    The review filter thresholds at 0.8, so every CSV import is flagged for review.
    """
    rows = parse(HEADER + "2026-08-12,SWIGGY,1240\n2026-08-13,zzzz,1\n")
    assert {row["confidence"] for row in rows} == {"0.78"}
