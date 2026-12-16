"""Dining tables and anonymous per-phone table sessions."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils import utcnow

if TYPE_CHECKING:
    from app.models.order import Order


class Table(Base):
    """A physical table, identified on printed QR codes by an opaque code."""

    __tablename__ = "tables"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(
        String(16), unique=True, nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(30), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    sessions: Mapped[list[TableSession]] = relationship(back_populates="table")
    orders: Mapped[list[Order]] = relationship(back_populates="table")


class TableSession(Base):
    """A customer's browser session at a table; no account is created."""

    __tablename__ = "table_sessions"
    __table_args__ = (
        Index("ix_table_sessions_table_closed", "table_id", "closed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    table_id: Mapped[int] = mapped_column(
        ForeignKey("tables.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    guest_name: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    table: Mapped[Table] = relationship(back_populates="sessions")
    orders: Mapped[list[Order]] = relationship(back_populates="table_session")
