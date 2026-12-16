"""Customer table-session schema."""

from pydantic import BaseModel, ConfigDict, Field

from app.models.order import OrderStatus
from app.schemas.common import Money, UtcDateTime
from app.schemas.table import TableRef


class SessionOrder(BaseModel):
    """Compact order row shown in the customer's "Your orders" list."""

    order_number: str
    status: OrderStatus
    total_amount: Money
    created_at: UtcDateTime


class SessionRead(BaseModel):
    active: bool
    expired: bool = False
    table: TableRef | None = None
    guest_name: str | None = None
    orders: list[SessionOrder] = Field(default_factory=list)


class GuestNameUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    guest_name: str | None = Field(default=None, max_length=80)
