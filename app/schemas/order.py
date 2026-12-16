"""Request and response models for the order API."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.models.order import OrderStatus
from app.schemas.common import Money, UtcDateTime
from app.schemas.table import TableRef

if TYPE_CHECKING:
    from app.models.order import Order


class OrderItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_item_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=50)


class OrderCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "example": {
                "customer_name": "Aarav",
                "table_number": "T-04",
                "notes": "No sugar",
                "items": [
                    {"menu_item_id": 1, "quantity": 2},
                    {"menu_item_id": 5, "quantity": 1},
                ],
            }
        },
    )

    customer_name: str | None = Field(default=None, max_length=80)
    table_number: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=255)
    items: list[OrderItemIn] = Field(min_length=1, max_length=50)


class OrderStatusUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"example": {"status": "PREPARING"}},
    )

    status: OrderStatus


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    menu_item_id: int
    name: str
    unit_price: Money
    quantity: int
    line_total: Money


class OrderStatusHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_status: OrderStatus | None
    to_status: OrderStatus
    changed_at: UtcDateTime


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    status: OrderStatus
    customer_name: str | None
    table_number: str | None
    table: TableRef | None
    notes: str | None
    items: list[OrderItemRead]
    total_amount: Money
    created_at: UtcDateTime
    updated_at: UtcDateTime
    status_history: list[OrderStatusHistoryRead]


class OrderSummary(BaseModel):
    """Compact row used by the staff board and real-time events."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    status: OrderStatus
    customer_name: str | None
    table_number: str | None
    table: TableRef | None
    items: list[OrderItemRead]
    item_count: int
    total_amount: Money
    created_at: UtcDateTime
    updated_at: UtcDateTime

    @classmethod
    def from_order(cls, order: "Order") -> "OrderSummary":
        return cls(
            id=order.id,
            order_number=order.order_number,
            status=order.status,
            customer_name=order.customer_name,
            table_number=order.table_number,
            table=TableRef.model_validate(order.table) if order.table else None,
            items=[OrderItemRead.model_validate(item) for item in order.items],
            item_count=sum(item.quantity for item in order.items),
            total_amount=order.total_amount,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )
