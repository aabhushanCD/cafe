"""Shared schema pieces: money, UTC timestamps, pagination, error envelope."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Any, Generic, TypeVar

from pydantic import BaseModel, PlainSerializer


def _serialize_money(value: Decimal) -> float:
    return float(value)


def _serialize_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# Exact Decimals internally, plain JSON numbers on the wire.
Money = Annotated[Decimal, PlainSerializer(_serialize_money, return_type=float)]
UtcDateTime = Annotated[datetime, PlainSerializer(_serialize_datetime, return_type=str)]

ItemT = TypeVar("ItemT")


class Page(BaseModel, Generic[ItemT]):
    """Standard paginated list envelope."""

    items: list[ItemT]
    total: int
    limit: int
    offset: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
