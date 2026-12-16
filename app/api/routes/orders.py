"""Order endpoints plus the real-time broadcasts they trigger."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import (
    Pagination,
    get_table_session_optional,
    pagination,
    require_staff,
    require_table_session,
)
from app.database import get_db
from app.exceptions import ForbiddenError, UnauthorizedError
from app.models import Order, OrderStatus, TableSession
from app.schemas.common import ErrorResponse, Page
from app.schemas.order import (
    OrderCreate,
    OrderRead,
    OrderStatusUpdate,
    OrderSummary,
)
from app.services import order_service
from app.services.realtime import manager
from app.services.table_service import COOKIE_NAME

router = APIRouter(prefix="/orders", tags=["Orders"])

ERROR_RESPONSES = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
}


async def _publish_new_order(order: Order) -> None:
    payload = OrderSummary.from_order(order).model_dump(mode="json")
    await manager.broadcast_staff("order.created", payload)
    if order.table_session_id:
        await manager.broadcast_session(
            order.table_session_id, "order.created", payload
        )


async def _publish_status_change(order: Order, previous: OrderStatus) -> None:
    payload = OrderSummary.from_order(order).model_dump(mode="json")
    payload["previous_status"] = previous.value
    await manager.broadcast_staff("order.status_changed", payload)
    if order.table_session_id:
        await manager.broadcast_session(
            order.table_session_id, "order.status_changed", payload
        )
    await manager.broadcast_order(order.order_number, "order.status_changed", payload)


@router.post(
    "",
    response_model=OrderRead,
    status_code=201,
    summary="Place a new order (table comes from the QR session)",
    responses={401: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def create_order(
    payload: OrderCreate,
    request: Request,
    db: Session = Depends(get_db),
    table_session: TableSession | None = Depends(get_table_session_optional),
):
    has_cookie = COOKIE_NAME in request.cookies
    if has_cookie and table_session is None:
        raise UnauthorizedError(
            "Your table session has expired. Please scan the table QR code again.",
            code="TABLE_SESSION_EXPIRED",
        )

    order = order_service.create_order(db, payload, table_session)
    await _publish_new_order(order)
    return order


@router.get(
    "",
    response_model=Page[OrderSummary],
    summary="List orders for the staff board",
    dependencies=[Depends(require_staff)],
)
def list_orders(
    status: OrderStatus | None = Query(default=None, description="Filter by status"),
    order_date: date | None = Query(
        default=None,
        alias="date",
        description="Filter by creation date (server timezone, YYYY-MM-DD)",
    ),
    table_id: int | None = Query(
        default=None, gt=0, description="Filter by table"
    ),
    page: Pagination = Depends(pagination),
    db: Session = Depends(get_db),
):
    orders, total = order_service.list_orders(
        db,
        status=status,
        order_date=order_date,
        table_id=table_id,
        limit=page.limit,
        offset=page.offset,
    )
    return Page[OrderSummary](
        items=[OrderSummary.from_order(order) for order in orders],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/{order_number}",
    response_model=OrderRead,
    summary="Get order details, items and status history",
    responses={404: {"model": ErrorResponse}},
)
def get_order(order_number: str, db: Session = Depends(get_db)):
    return order_service.get_order(db, order_number)


@router.patch(
    "/{order_number}/status",
    response_model=OrderRead,
    summary="Change order status (staff)",
    responses=ERROR_RESPONSES,
    dependencies=[Depends(require_staff)],
)
async def update_order_status(
    order_number: str,
    payload: OrderStatusUpdate,
    db: Session = Depends(get_db),
):
    order, previous = order_service.change_status(db, order_number, payload.status)
    if order.status != previous:
        await _publish_status_change(order, previous)
    return order


@router.post(
    "/{order_number}/cancel",
    response_model=OrderRead,
    summary="Cancel your own order from the table session",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def cancel_own_order(
    order_number: str,
    db: Session = Depends(get_db),
    table_session: TableSession = Depends(require_table_session),
):
    order = order_service.get_order(db, order_number)
    if order.table_session_id != table_session.id:
        raise ForbiddenError(
            "This order belongs to a different table session.",
            code="ORDER_NOT_YOURS",
        )

    order, previous = order_service.change_status(
        db, order_number, OrderStatus.CANCELLED
    )
    if order.status != previous:
        await _publish_status_change(order, previous)
    return order
