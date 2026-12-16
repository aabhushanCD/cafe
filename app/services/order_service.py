"""Order creation, lookup, listing and status transitions.

All monetary values are computed here from the database, never from the
client, and every order line stores a snapshot of the menu item.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.exceptions import ConflictError, InvalidTransitionError, NotFoundError
from app.models import (
    MenuItem,
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    TableSession,
)
from app.schemas.order import OrderCreate
from app.utils import to_money, utcnow

# Single source of truth for the order lifecycle.
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.COMPLETED, OrderStatus.CANCELLED},
    OrderStatus.COMPLETED: set(),
    OrderStatus.CANCELLED: set(),
}

MAX_QUANTITY_PER_ITEM = 50


def create_order(
    db: Session,
    payload: OrderCreate,
    table_session: TableSession | None = None,
) -> Order:
    """Create an order with server-side pricing and an auditable timeline.

    When the customer scanned a table QR, the table and guest name come from
    the session cookie, never from the request body.
    """
    requested: dict[int, int] = {}
    for line in payload.items:
        requested[line.menu_item_id] = requested.get(line.menu_item_id, 0) + line.quantity

    over_limit = [
        item_id for item_id, quantity in requested.items() if quantity > MAX_QUANTITY_PER_ITEM
    ]
    if over_limit:
        raise ConflictError(
            f"At most {MAX_QUANTITY_PER_ITEM} units of a single item can be ordered.",
            code="QUANTITY_LIMIT_EXCEEDED",
            details={"menu_item_ids": over_limit},
        )

    menu_items = list(db.scalars(select(MenuItem).where(MenuItem.id.in_(requested))))
    by_id = {item.id: item for item in menu_items}

    missing = [item_id for item_id in requested if item_id not in by_id]
    if missing:
        raise ConflictError(
            "Some items do not exist on the menu.",
            code="MENU_ITEM_NOT_FOUND",
            details={"menu_item_ids": missing},
        )

    unavailable = [
        {"menu_item_id": item.id, "name": item.name}
        for item in menu_items
        if not item.is_available
    ]
    if unavailable:
        raise ConflictError(
            "Some items are currently unavailable.",
            code="MENU_ITEM_UNAVAILABLE",
            details=unavailable,
        )

    guest_name = payload.customer_name or None
    table_number = payload.table_number or None
    table_id = None
    table_session_id = None

    if table_session is not None:
        table_number = table_session.table.label
        table_id = table_session.table_id
        table_session_id = table_session.id
        if payload.customer_name:
            table_session.guest_name = payload.customer_name
        guest_name = payload.customer_name or table_session.guest_name

    order = Order(
        # Temporary unique value; replaced with the public number after flush.
        order_number=f"TMP-{uuid4().hex[:12]}",
        customer_name=guest_name,
        table_number=table_number,
        table_id=table_id,
        table_session_id=table_session_id,
        notes=payload.notes or None,
        status=OrderStatus.PENDING,
    )

    total = Decimal("0.00")
    for item_id, quantity in requested.items():
        menu_item = by_id[item_id]
        unit_price = to_money(menu_item.price)
        line_total = to_money(unit_price * quantity)
        total += line_total
        order.items.append(
            OrderItem(
                menu_item_id=menu_item.id,
                item_name=menu_item.name,
                unit_price=unit_price,
                quantity=quantity,
                line_total=line_total,
            )
        )

    order.total_amount = to_money(total)
    order.status_history.append(
        OrderStatusHistory(from_status=None, to_status=OrderStatus.PENDING)
    )

    db.add(order)
    db.flush()  # assigns the primary key so the public number can be built
    order.order_number = f"ORD-{order.id:05d}"
    db.commit()
    return get_order(db, order.order_number)


def get_order(db: Session, order_number: str) -> Order:
    statement = (
        select(Order)
        .where(Order.order_number == order_number.strip().upper())
        .options(
            selectinload(Order.items),
            selectinload(Order.status_history),
            joinedload(Order.table),
        )
    )
    order = db.scalar(statement)
    if order is None:
        raise NotFoundError(
            f"Order '{order_number}' does not exist.",
            code="ORDER_NOT_FOUND",
        )
    return order


def list_orders(
    db: Session,
    *,
    status: OrderStatus | None = None,
    order_date: date | None = None,
    table_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Order], int]:
    conditions = []
    if status is not None:
        conditions.append(Order.status == status)
    if table_id is not None:
        conditions.append(Order.table_id == table_id)
    if order_date is not None:
        start = datetime.combine(order_date, time.min)
        end = start + timedelta(days=1)
        conditions.append(Order.created_at >= start)
        conditions.append(Order.created_at < end)

    total = db.scalar(select(func.count()).select_from(Order).where(*conditions)) or 0

    statement = (
        select(Order)
        .options(selectinload(Order.items), joinedload(Order.table))
        .where(*conditions)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(statement)), total


def change_status(
    db: Session, order_number: str, new_status: OrderStatus
) -> tuple[Order, OrderStatus]:
    """Move an order to ``new_status``.

    Returns the refreshed order and the previous status. Asking for the status
    an order already has is an idempotent no-op.
    """
    order = get_order(db, order_number)
    current_status = order.status

    if current_status == new_status:
        return order, current_status

    allowed = ALLOWED_TRANSITIONS[current_status]
    if new_status not in allowed:
        raise InvalidTransitionError(
            f"Cannot change status from {current_status.value} to {new_status.value}.",
            details={"allowed": sorted(status.value for status in allowed)},
        )

    # Compare-and-set: only succeeds if nobody else changed the status first.
    result = db.execute(
        update(Order)
        .where(Order.id == order.id, Order.status == current_status)
        .values(status=new_status, updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ConflictError(
            "The order changed while you were updating it. Reload and try again.",
            code="ORDER_STATUS_CHANGED",
        )

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=current_status,
            to_status=new_status,
        )
    )
    db.commit()
    db.expire_all()
    return get_order(db, order.order_number), current_status
