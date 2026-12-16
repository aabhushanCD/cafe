"""Reusable API dependencies."""

from dataclasses import dataclass

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.exceptions import UnauthorizedError
from app.models import TableSession
from app.services import table_service
from app.services.table_service import COOKIE_NAME


@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int


def pagination(
    limit: int = Query(default=50, ge=1, le=100, description="Page size"),
    offset: int = Query(default=0, ge=0, description="Rows to skip"),
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


def get_table_session_optional(
    request: Request, db: Session = Depends(get_db)
) -> TableSession | None:
    """Resolve the phone's table session cookie, if any."""
    return table_service.get_open_session(db, request.cookies.get(COOKIE_NAME))


def require_table_session(
    session: TableSession | None = Depends(get_table_session_optional),
) -> TableSession:
    if session is None:
        raise UnauthorizedError(
            "Your table session has expired. Please scan the table QR code again.",
            code="TABLE_SESSION_EXPIRED",
        )
    return session


def require_staff(request: Request) -> None:
    """Guard staff endpoints; auth is skipped when no PIN is configured."""
    if not settings.staff_pin:
        return
    if not request.session.get("staff_ok"):
        raise UnauthorizedError(
            "Staff login required.",
            code="STAFF_AUTH_REQUIRED",
        )


def staff_logged_in(request: Request) -> bool:
    return not settings.staff_pin or bool(request.session.get("staff_ok"))
