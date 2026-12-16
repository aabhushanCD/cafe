"""In-memory WebSocket registry for live order updates.

This is deliberately small: one process, two channels.

* ``staff``  - every order event (new order, status change)
* ``order``  - events for one order number, used by the customer tracker

Broadcasts are best-effort. A slow or disconnected browser must never break an
API request, so failures simply drop that socket.
"""

from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._staff: set[WebSocket] = set()
        self._customers: dict[str, set[WebSocket]] = defaultdict(set)
        self._sessions: dict[int, set[WebSocket]] = defaultdict(set)

    # -- staff channel -----------------------------------------------------
    async def connect_staff(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._staff.add(websocket)
        await self._send(
            websocket,
            {"event": "connected", "data": {"channel": "staff"}},
        )

    def disconnect_staff(self, websocket: WebSocket) -> None:
        self._staff.discard(websocket)

    async def broadcast_staff(self, event: str, data: dict[str, Any]) -> None:
        await self._broadcast(self._staff, {"event": event, "data": data})

    # -- per-order channel -------------------------------------------------
    async def connect_customer(self, websocket: WebSocket, order_number: str) -> None:
        await websocket.accept()
        self._customers[order_number].add(websocket)
        await self._send(
            websocket,
            {"event": "connected", "data": {"order_number": order_number}},
        )

    def disconnect_customer(self, websocket: WebSocket, order_number: str) -> None:
        sockets = self._customers.get(order_number)
        if sockets is None:
            return
        sockets.discard(websocket)
        if not sockets:
            self._customers.pop(order_number, None)

    async def broadcast_order(
        self, order_number: str, event: str, data: dict[str, Any]
    ) -> None:
        sockets = self._customers.get(order_number)
        if sockets:
            await self._broadcast(sockets, {"event": event, "data": data})

    # -- per-table session channel -----------------------------------------
    async def connect_session(
        self, websocket: WebSocket, session_id: int, table_label: str
    ) -> None:
        await websocket.accept()
        self._sessions[session_id].add(websocket)
        await self._send(
            websocket,
            {
                "event": "connected",
                "data": {"session_id": session_id, "table": table_label},
            },
        )

    def disconnect_session(self, websocket: WebSocket, session_id: int) -> None:
        sockets = self._sessions.get(session_id)
        if sockets is None:
            return
        sockets.discard(websocket)
        if not sockets:
            self._sessions.pop(session_id, None)

    async def broadcast_session(
        self, session_id: int, event: str, data: dict[str, Any]
    ) -> None:
        sockets = self._sessions.get(session_id)
        if sockets:
            await self._broadcast(sockets, {"event": event, "data": data})

    # -- internals ---------------------------------------------------------
    @staticmethod
    async def _send(websocket: WebSocket, payload: dict[str, Any]) -> None:
        try:
            await websocket.send_json(payload)
        except Exception:  # pragma: no cover - defensive
            pass

    @classmethod
    async def _broadcast(
        cls, sockets: set[WebSocket], payload: dict[str, Any]
    ) -> None:
        for websocket in list(sockets):
            try:
                await websocket.send_json(payload)
            except Exception:
                sockets.discard(websocket)


manager = ConnectionManager()
