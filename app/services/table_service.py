"""Dining tables, QR codes and anonymous per-phone table sessions."""

import io
import secrets
import socket
from datetime import datetime, timedelta, timezone

import segno
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import settings
from app.exceptions import NotFoundError
from app.models import Order, Table, TableSession
from app.schemas.table import TableCreate, TableUpdate
from app.utils import utcnow

COOKIE_NAME = "cafe_table"
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
CODE_LENGTH = 6


# ---------------------------------------------------------------- helpers
def _as_utc(value: datetime) -> datetime:
    """SQLite drops timezone info; treat stored values as UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _session_is_fresh(session: TableSession) -> bool:
    cutoff = utcnow() - timedelta(hours=settings.table_session_hours)
    return _as_utc(session.last_seen_at) >= cutoff


def _new_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if db.scalar(select(Table.id).where(Table.code == code)) is None:
            return code


def _lan_ip() -> str | None:
    """Best-effort LAN IP discovery (no packets are actually sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            return probe.getsockname()[0]
    except OSError:
        return None


def public_base_url(request=None) -> str:
    """Base URL used inside QR codes.

    Priority: explicit setting, then a non-local request host, then the
    laptop's detected LAN address so QRs work even when generated locally.
    """
    if settings.public_base_url:
        return settings.public_base_url.rstrip("/")

    if request is not None:
        host = request.url.hostname or ""
        if host and host not in ("localhost", "127.0.0.1", "::1"):
            return str(request.base_url).rstrip("/")

    lan_ip = _lan_ip()
    if lan_ip:
        port = request.url.port if request is not None else None
        if port:
            return f"http://{lan_ip}:{port}"
        return f"http://{lan_ip}:8000"
    return "http://localhost:8000"


def scan_url(code: str, request=None) -> str:
    return f"{public_base_url(request)}/t/{code}"


# ---------------------------------------------------------------- tables
def list_tables(db: Session) -> list[Table]:
    return list(db.scalars(select(Table).order_by(Table.id)))


def get_table(db: Session, code: str) -> Table:
    table = db.scalar(select(Table).where(Table.code == code.strip().lower()))
    if table is None or not table.is_active:
        raise NotFoundError(
            "This table QR code is not recognized or the table is inactive.",
            code="TABLE_NOT_FOUND",
        )
    return table


def get_table_any(db: Session, code: str) -> Table:
    table = db.scalar(select(Table).where(Table.code == code.strip().lower()))
    if table is None:
        raise NotFoundError(
            f"Table '{code}' does not exist.",
            code="TABLE_NOT_FOUND",
        )
    return table


def create_table(db: Session, payload: TableCreate) -> Table:
    table = Table(code=_new_code(db), label=payload.label, is_active=True)
    db.add(table)
    db.commit()
    db.refresh(table)
    return table


def update_table(db: Session, code: str, payload: TableUpdate) -> Table:
    table = get_table_any(db, code)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is not None:
            setattr(table, field, value)
    db.commit()
    db.refresh(table)
    return table


def clear_table_sessions(db: Session, code: str) -> int:
    """Close every open phone session at a table; returns the count closed."""
    table = get_table_any(db, code)
    sessions = list(
        db.scalars(
            select(TableSession).where(
                TableSession.table_id == table.id,
                TableSession.closed_at.is_(None),
            )
        )
    )
    now = utcnow()
    for session in sessions:
        session.closed_at = now
    db.commit()
    return len(sessions)


# ---------------------------------------------------------------- sessions
def start_session(
    db: Session, table: Table, existing_token: str | None = None
) -> TableSession:
    """Reuse this phone's open session at the same table, else create one."""
    if existing_token:
        existing = get_session_by_token(db, existing_token)
        if (
            existing
            and existing.closed_at is None
            and existing.table_id == table.id
            and _session_is_fresh(existing)
        ):
            existing.last_seen_at = utcnow()
            db.commit()
            return existing

    session = TableSession(
        token=secrets.token_urlsafe(32),
        table_id=table.id,
        last_seen_at=utcnow(),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_session_by_token(db: Session, token: str) -> TableSession | None:
    return db.scalar(
        select(TableSession)
        .options(joinedload(TableSession.table))
        .where(TableSession.token == token)
    )


def get_open_session(db: Session, token: str | None) -> TableSession | None:
    """Return a valid open session, refreshing its last-seen timestamp."""
    if not token:
        return None
    session = get_session_by_token(db, token)
    if session is None or session.closed_at is not None:
        return None
    if not session.table.is_active or not _session_is_fresh(session):
        return None
    if utcnow() - _as_utc(session.last_seen_at) > timedelta(minutes=1):
        session.last_seen_at = utcnow()
        db.commit()
    return session


def set_guest_name(db: Session, session: TableSession, name: str | None) -> None:
    session.guest_name = name or None
    db.commit()


def session_orders(
    db: Session, session_id: int, limit: int = 20
) -> list[Order]:
    statement = (
        select(Order)
        .where(Order.table_session_id == session_id)
        .options(selectinload(Order.items), joinedload(Order.table))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
    )
    return list(db.scalars(statement))


# ---------------------------------------------------------------- QR codes
def qr_png(url: str) -> bytes:
    buffer = io.BytesIO()
    segno.make(url, error="m").save(buffer, kind="png", scale=8, border=2)
    return buffer.getvalue()
