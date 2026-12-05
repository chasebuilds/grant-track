from decimal import Decimal

import pytest

from grant_track.money import (
    MoneyError,
    cents,
    fmt_money,
    fmt_pct,
    pct,
    to_decimal,
    to_money,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("100", "100.00"),
        ("1,234.56", "1234.56"),
        ("$1,234.56", "1234.56"),
        (" 42.10 ", "42.10"),
        ("(15.00)", "-15.00"),
        ("-15.00", "-15.00"),
        (7, "7.00"),
        (Decimal("3.333"), "3.33"),
        ("0.005", "0.01"),
        ("0.004", "0.00"),
        ("2.675", "2.68"),
        ("-2.675", "-2.68"),
        ("1.005", "1.01"),
    ],
)
def test_to_money(raw, expected):
    assert to_money(raw) == Decimal(expected)


@pytest.mark.parametrize("bad", [1.5, 0.1, True, None, "", "abc", "1.2.3", "NaN", "Infinity", [1]])
def test_to_money_rejects(bad):
    with pytest.raises(MoneyError):
        to_money(bad)


def test_float_message_points_to_strings():
    with pytest.raises(MoneyError, match="float"):
        to_decimal(0.1)


def test_percent_sign_allowed_for_numbers():
    assert to_decimal("12.5%") == Decimal("12.5")


@pytest.mark.parametrize(
    ("value", "expected"),
    [("0.125", "0.13"), ("0.135", "0.14"), ("0.145", "0.15"), ("-0.125", "-0.13"), ("10", "10.00")],
)
def test_cents_half_up_not_bankers(value, expected):
    assert cents(Decimal(value)) == Decimal(expected)


@pytest.mark.parametrize(
    ("n", "d", "expected"),
    [("1", "3", "33.3"), ("2", "3", "66.7"), ("1", "8", "12.5"), ("5", "0", "0.0"), ("150", "100", "150.0"), ("1", "16", "6.3")],
)
def test_pct(n, d, expected):
    assert pct(Decimal(n), Decimal(d)) == Decimal(expected)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1234.5", "$1,234.50"), ("-1234.5", "-$1,234.50"), ("0", "$0.00"), ("1000000", "$1,000,000.00"), ("0.005", "$0.01")],
)
def test_fmt_money(value, expected):
    assert fmt_money(Decimal(value)) == expected


def test_fmt_pct():
    assert fmt_pct(Decimal("12.25")) == "12.3%"


def test_results_are_decimal_not_float():
    assert isinstance(to_money("1.10"), Decimal)
    assert to_money("1.10") + to_money("2.20") == Decimal("3.30")
