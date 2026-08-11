"""Coverage for the functions that decide what a statement line actually means.

These are pure, need no database, and every figure in the product passes through
them. Where a test documents surprising behaviour rather than desirable behaviour,
the test name says so.
"""

from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.services.intelligence import (
    categorize,
    duplicate_key,
    normalize_merchant,
    parse_amount,
)

# --- normalize_merchant -------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("AMZN Mktp IN", "Amazon"),
        ("AMAZON.IN", "Amazon"),
        ("amazon seller services", "Amazon"),
        ("SWIGGY INSTAMART", "Swiggy"),
        ("NETFLIX.COM", "Netflix"),
    ],
)
def test_known_merchants_collapse_to_one_name(raw, expected):
    assert normalize_merchant(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("BSES ELECTRICITY", "Bses Electricity"),
        ("hdfc bank ltd", "Hdfc Bank Ltd"),
        ("UPI-BLINKIT-8892", "Upi Blinkit 8892"),
    ],
)
def test_unknown_merchants_are_tidied_not_renamed(raw, expected):
    assert normalize_merchant(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "!!!", "***---"])
def test_merchant_with_no_letters_becomes_unknown(raw):
    assert normalize_merchant(raw) == "Unknown"


def test_alias_matching_is_substring_based_and_over_matches():
    """Known limitation: any name containing an alias is rewritten to it.

    'Amazonia Coffee' is not Amazon. Recorded so a future fix has a failing anchor.
    """
    assert normalize_merchant("AMAZONIA COFFEE HOUSE") == "Amazon"
    assert normalize_merchant("NETFLIXER MEDIA") == "Netflix"


# --- categorize ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("merchant", "expected"),
    [
        ("Swiggy", "Food and Dining"),
        ("Zomato", "Food and Dining"),
        ("Amazon", "Shopping"),
        ("Flipkart", "Shopping"),
        ("Netflix", "Subscriptions"),
        ("BSES Electricity", "Utilities"),
        ("Uber", "Travel"),
        ("Apollo Pharmacy", "Healthcare"),
    ],
)
def test_known_merchants_get_a_category(merchant, expected):
    assert categorize(merchant) == expected


def test_unknown_merchants_are_uncategorized():
    assert categorize("Blinkit") == "Uncategorized"
    assert categorize("") == "Uncategorized"


def test_the_raw_description_is_searched_too():
    assert categorize("Unknown", "PAYMENT TO RESTAURANT XYZ") == "Food and Dining"


def test_keyword_matching_can_pick_the_wrong_category():
    """Known limitation: 'prime' belongs to Subscriptions, so a steakhouse matches it."""
    assert categorize("PRIME STEAKHOUSE") == "Subscriptions"
    assert categorize("GOOGLE CLOUD PLATFORM") == "Subscriptions"


def test_the_first_matching_rule_wins():
    """Both Food and Subscriptions match; Food is declared first so it takes it."""
    assert categorize("SWIGGY NETFLIX BUNDLE") == "Food and Dining"


# --- parse_amount -------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1240", "1240"),
        ("1240.50", "1240.50"),
        ("1,240.50", "1240.50"),
        ("INR 1,240.50", "1240.50"),
        ("Rs. 1240", "1240"),
        ("Rs.1,240.50", "1240.50"),
        ("₹1,240", "1240"),
        ("1240.00 Dr", "1240.00"),
        ("1,240.50/-", "1240.50"),
        ("  2399.50  ", "2399.50"),
        ("0", "0"),
    ],
)
def test_amounts_are_read_through_currency_noise(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


def test_a_currency_prefix_ending_in_a_dot_is_not_read_as_a_decimal_point():
    """Regression: 'Rs. 1240' used to parse as 0.1240, a 10,000x under-count."""
    assert parse_amount("Rs. 1240") == Decimal("1240")
    assert parse_amount("Rs. 1240") == parse_amount("1240")


def test_negative_amounts_lose_their_sign():
    """Known limitation, and it matters for bank statements.

    abs() means a credit, refund, or reversal parses as a positive charge. Direction
    has to come from the adapter, not from the amount string.
    """
    assert parse_amount("-500.00") == Decimal("500.00")
    assert parse_amount("500.00") == parse_amount("-500.00")


def test_ambiguous_european_format_is_rejected_rather_than_guessed():
    """1.240,50 means 1240.50 in some locales. Refusing beats importing 1.24050."""
    with pytest.raises(HTTPException):
        parse_amount("1.240,50")


@pytest.mark.parametrize("raw", ["", None, "abc", "N/A", "--", "1.2.3", "12 34"])
def test_unparseable_amounts_raise_a_clear_400(raw):
    with pytest.raises(HTTPException) as caught:
        parse_amount(raw)
    assert caught.value.status_code == 400
    assert "Invalid amount" in caught.value.detail


# --- duplicate_key ------------------------------------------------------------


def base_row(**overrides):
    return {
        "merchant": "Swiggy",
        "transaction_date": date(2026, 8, 12),
        "amount": Decimal("1240.00"),
        **overrides,
    }


def test_identical_rows_share_a_key():
    assert duplicate_key(base_row()) == duplicate_key(base_row())


def test_merchant_case_does_not_break_matching():
    assert duplicate_key(base_row(merchant="SWIGGY")) == duplicate_key(base_row(merchant="swiggy"))


def test_amount_precision_is_normalised():
    assert duplicate_key(base_row(amount=Decimal("1240"))) == duplicate_key(
        base_row(amount=Decimal("1240.00"))
    )
    assert duplicate_key(base_row(amount="1240.00")) == duplicate_key(
        base_row(amount=Decimal("1240.0"))
    )


@pytest.mark.parametrize(
    "difference",
    [
        {"merchant": "Zomato"},
        {"transaction_date": date(2026, 8, 13)},
        {"amount": Decimal("1240.01")},
    ],
)
def test_any_field_differing_makes_a_different_key(difference):
    assert duplicate_key(base_row()) != duplicate_key(base_row(**difference))


def test_a_day_apart_is_not_matched():
    """Known limitation: the same purchase reported by two sources a day apart, or
    with a different merchant string, will not be recognised as one event."""
    assert duplicate_key(base_row()) != duplicate_key(
        base_row(transaction_date=date(2026, 8, 13))
    )
    assert duplicate_key(base_row()) != duplicate_key(base_row(merchant="SWIGGY INSTAMART"))
