"""WebSocket endpoints.

The server only pushes notifications; clients fetch the current state over
HTTP on (re)connect. That keeps the protocol trivial and the REST API the
single source of truth.
"""

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.services import table_service
from app.services.realtime import manager
from app.services.table_service import COOKIE_NAME

router = APIRouter(tags=["Realtime"])


@router.websocket("/ws/staff")
async def staff_updates(websocket: WebSocket) -> None:
    if settings.staff_pin and not websocket.session.get("staff_ok"):
        await websocket.accept()
        await websocket.send_json(
            {"event": "error", "data": {"code": "STAFF_AUTH_REQUIRED"}}
        )
        await websocket.close(code=4401)
        return

    await manager.connect_staff(websocket)
    try:
        while True:
            # The client has no commands to send; receiving keeps the socket
            # open and lets us notice disconnects promptly.
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect_staff(websocket)
    except Exception:  # pragma: no cover - defensive
        manager.disconnect_staff(websocket)


@router.websocket("/ws/session")
async def session_updates(
    websocket: WebSocket, db: Session = Depends(get_db)
) -> None:
    token = websocket.cookies.get(COOKIE_NAME)
    session = table_service.get_open_session(db, token)
    if session is None:
        await websocket.accept()
        await websocket.send_json(
            {"event": "error", "data": {"code": "TABLE_SESSION_EXPIRED"}}
        )
        await websocket.close(code=4401)
        return

    await manager.connect_session(websocket, session.id, session.table.label)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect_session(websocket, session.id)
    except Exception:  # pragma: no cover - defensive
        manager.disconnect_session(websocket, session.id)


@router.websocket("/ws/orders/{order_number}")
async def order_updates(websocket: WebSocket, order_number: str) -> None:
    key = order_number.strip().upper()
    await manager.connect_customer(websocket, key)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect_customer(websocket, key)
    except Exception:  # pragma: no cover - defensive
        manager.disconnect_customer(websocket, key)
