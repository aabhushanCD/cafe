"""Minimal shared-PIN staff login backed by a signed cookie session."""

import secrets
import time
from collections import defaultdict

from fastapi import APIRouter, Request

from app.config import settings
from app.exceptions import AppError, UnauthorizedError
from app.schemas.auth import StaffLogin

router = APIRouter(prefix="/staff", tags=["Staff auth"])

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 60
_failures: dict[str, list[float]] = defaultdict(list)


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_rate_limit(key: str) -> None:
    now = time.monotonic()
    attempts = [stamp for stamp in _failures[key] if now - stamp < WINDOW_SECONDS]
    _failures[key] = attempts
    if len(attempts) >= MAX_ATTEMPTS:
        raise AppError(
            "Too many PIN attempts. Wait a minute and try again.",
            status_code=429,
            code="TOO_MANY_ATTEMPTS",
        )


@router.post("/login", summary="Log in with the shared staff PIN")
def login(payload: StaffLogin, request: Request):
    if not settings.staff_pin:
        raise AppError(
            "Staff PIN is not configured on the server.",
            status_code=503,
            code="STAFF_PIN_NOT_CONFIGURED",
        )

    key = _client_key(request)
    _check_rate_limit(key)

    if not secrets.compare_digest(payload.pin, settings.staff_pin):
        _failures[key].append(time.monotonic())
        raise UnauthorizedError("Incorrect PIN.", code="INVALID_PIN")

    _failures.pop(key, None)
    request.session.clear()
    request.session["staff_ok"] = True
    return {"ok": True}


@router.post("/logout", summary="Log out of the staff board")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}
