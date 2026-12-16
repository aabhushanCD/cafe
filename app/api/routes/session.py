"""Table QR landing and the anonymous customer session API."""

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import require_table_session
from app.config import settings
from app.database import get_db
from app.exceptions import NotFoundError
from app.models import TableSession
from app.schemas.session import GuestNameUpdate, SessionOrder, SessionRead
from app.schemas.table import TableRef
from app.services import table_service
from app.services.table_service import COOKIE_NAME

router = APIRouter(prefix="/api", tags=["Sessions"])
scan_router = APIRouter(tags=["Sessions"])

INVALID_TABLE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Table not found &middot; ADA Corporation</title>
  <style>
    body { margin: 0; min-height: 100vh; display: grid; place-items: center;
           background: #f7f2ec; color: #2b211c;
           font-family: "Segoe UI", system-ui, sans-serif; padding: 24px; }
    .card { max-width: 380px; background: #fffdfa; border: 1px solid #e8ddd2;
            border-radius: 20px; padding: 28px; text-align: center;
            box-shadow: 0 16px 40px rgba(78, 52, 34, 0.1); }
    h1 { font-family: Georgia, serif; font-size: 24px; margin: 0 0 8px; }
    p { color: #8b7a6e; margin: 0 0 18px; line-height: 1.5; }
    a { display: inline-block; background: #b4562a; color: #fff; padding: 10px 18px;
        border-radius: 12px; text-decoration: none; font-weight: 600; }
  </style>
</head>
<body>
  <div class="card">
    <div style="font-size: 40px" aria-hidden="true">&#9749;</div>
    <h1>Table QR not recognized</h1>
    <p>This QR code is old or the table is currently inactive.
       Please ask a staff member for a fresh code.</p>
    <a href="/">Open the menu</a>
    <p style="margin: 16px 0 0; font-size: 11px; color: #8b7a6e;">
      &copy; 2026 ADA Corporation Pvt. Ltd. All rights reserved.
    </p>
  </div>
</body>
</html>"""


def _session_read(db: Session, session: TableSession) -> SessionRead:
    orders = table_service.session_orders(db, session.id)
    return SessionRead(
        active=True,
        table=TableRef.model_validate(session.table),
        guest_name=session.guest_name,
        orders=[
            SessionOrder(
                order_number=order.order_number,
                status=order.status,
                total_amount=order.total_amount,
                created_at=order.created_at,
            )
            for order in orders
        ],
    )


@scan_router.get("/t/{code}", include_in_schema=False)
def scan_table(code: str, request: Request, db: Session = Depends(get_db)):
    """Entry point for printed QR codes: bind this phone to a table."""
    try:
        table = table_service.get_table(db, code)
    except NotFoundError:
        return HTMLResponse(INVALID_TABLE_HTML, status_code=404)

    session = table_service.start_session(
        db, table, request.cookies.get(COOKIE_NAME)
    )
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        session.token,
        max_age=settings.table_session_hours * 3600,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return response


@router.get(
    "/session",
    response_model=SessionRead,
    summary="Current table session and its orders",
)
def read_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return SessionRead(active=False)

    session = table_service.get_open_session(db, token)
    if session is None:
        response.delete_cookie(COOKIE_NAME, path="/")
        return SessionRead(active=False, expired=True)

    return _session_read(db, session)


@router.patch(
    "/session",
    response_model=SessionRead,
    summary="Save the optional guest name for this table session",
)
def update_session(
    payload: GuestNameUpdate,
    db: Session = Depends(get_db),
    session: TableSession = Depends(require_table_session),
):
    table_service.set_guest_name(db, session, payload.guest_name)
    return _session_read(db, session)
