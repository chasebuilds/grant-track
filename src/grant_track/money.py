"""Decimal money helpers.

Every amount is a ``decimal.Decimal``. Floats are rejected on purpose: binary
floating point cannot hold most cent values exactly. Rounding is always
ROUND_HALF_UP to the cent (0.005 rounds away from zero), applied once at each
documented step, never on intermediate products.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
TENTH = Decimal("0.1")
HUNDRED = Decimal("100")
ZERO = Decimal("0")


class MoneyError(ValueError):
    """Raised when a value cannot be read as an exact amount."""


def to_decimal(value: object, *, what: str = "amount") -> Decimal:
    """Parse ``value`` into a Decimal without ever going through float."""
    if isinstance(value, bool):
        raise MoneyError(f"{what}: booleans are not amounts")
    if isinstance(value, float):
        raise MoneyError(f"{what}: float {value!r} rejected, write it as a string")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, str):
        text = value.strip().replace(",", "").replace("$", "")
        if text.endswith("%"):
            text = text[:-1].strip()
        negative = text.startswith("(") and text.endswith(")")
        if negative:
            text = text[1:-1].strip()
        if not text:
            raise MoneyError(f"{what}: empty value")
        try:
            result = Decimal(text)
        except InvalidOperation as exc:
            raise MoneyError(f"{what}: {value!r} is not a number") from exc
        if negative:
            result = -result
    else:
        raise MoneyError(f"{what}: unsupported type {type(value).__name__}")
    if not result.is_finite():
        raise MoneyError(f"{what}: {value!r} is not finite")
    return result


def to_money(value: object, *, what: str = "amount") -> Decimal:
    """Parse and round half-up to cents."""
    return cents(to_decimal(value, what=what))


def cents(value: Decimal) -> Decimal:
    """Round half-up to two decimal places."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def pct(numer: Decimal, denom: Decimal) -> Decimal:
    """``numer / denom`` as a percent rounded half-up to one decimal place."""
    if denom == 0:
        return ZERO.quantize(TENTH)
    return (numer * HUNDRED / denom).quantize(TENTH, rounding=ROUND_HALF_UP)


def fmt_money(value: Decimal) -> str:
    """``-1234.5`` -> ``-$1,234.50``."""
    value = cents(value)
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.2f}"


def fmt_pct(value: Decimal) -> str:
    return f"{value.quantize(TENTH, rounding=ROUND_HALF_UP)}%"
