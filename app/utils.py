"""Small shared helpers used by models and services."""

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def utcnow() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_money(value: Decimal | int | float | str) -> Decimal:
    """Quantize a numeric value to two decimal places (banker-safe rounding)."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
