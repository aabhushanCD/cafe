"""Import every model so ``Base.metadata`` is complete."""

from app.database import Base
from app.models.menu import Category, MenuItem
from app.models.order import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.models.table import Table, TableSession

__all__ = [
    "Base",
    "Category",
    "MenuItem",
    "Order",
    "OrderItem",
    "OrderStatus",
    "OrderStatusHistory",
    "Table",
    "TableSession",
]
