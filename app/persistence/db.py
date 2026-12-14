"""Database engine, schema and the async session factory (SQLAlchemy 2.0)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    event,
    inspect,
    text,
)
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.pool import StaticPool


class UTCDateTime(TypeDecorator):
    """Stores naive UTC, always returns timezone-aware UTC."""
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: Optional[datetime], dialect: Any) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime given to a UTC column")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: Optional[datetime], dialect: Any) -> Optional[datetime]:
        return value.replace(tzinfo=timezone.utc) if value is not None else None


class Base(DeclarativeBase):
    pass


class BookingRow(Base):
    __tablename__ = "bookings"
    booking_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    action: Mapped[str] = mapped_column(String(32))
    intercepted: Mapped[bool] = mapped_column(Boolean)
    alert_priority: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    slot_start: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    slot_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    clinician_role: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    alert_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    triage_level: Mapped[int] = mapped_column(Integer)
    assessment: Mapped[dict] = mapped_column(JSON)


class AlertRow(Base):
    __tablename__ = "alerts"
    alert_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    priority: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), index=True)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    triage_level: Mapped[int] = mapped_column(Integer)
    assessment_id: Mapped[str] = mapped_column(String(64))
    flags: Mapped[list] = mapped_column(JSON)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    booking_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    patient_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    assigned_to: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    escalation_step: Mapped[int] = mapped_column(Integer, default=0)
    ack_deadline: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=0)
    events: Mapped[list["AlertEventRow"]] = relationship(
        order_by="AlertEventRow.id", lazy="selectin", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_alerts_open_deadline", "status", "ack_deadline"),)


class AlertEventRow(Base):
    __tablename__ = "alert_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.alert_id"), index=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime)
    event: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str] = mapped_column(Text, default="")


class StaffRow(Base):
    __tablename__ = "staff"
    staff_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(32))
    languages: Mapped[list] = mapped_column(JSON)
    on_duty: Mapped[bool] = mapped_column(Boolean)
    escalation_rank: Mapped[int] = mapped_column(Integer)


class UserRow(Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16))
    password_hash: Mapped[str] = mapped_column(String(256))
    staff_id: Mapped[Optional[str]] = mapped_column(ForeignKey("staff.staff_id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class TelegramLinkRow(Base):
    """A clinician's Telegram chat (Connect Telegram). A new table, so existing databases just gain it."""
    __tablename__ = "telegram_links"
    staff_id: Mapped[str] = mapped_column(ForeignKey("staff.staff_id"), primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(32), index=True)
    display: Mapped[str] = mapped_column(String(128), default="")
    linked_at: Mapped[datetime] = mapped_column(UTCDateTime)


class TelegramCodeRow(Base):
    """One-time link codes: only a SHA-256 hash is stored, never the code itself."""
    __tablename__ = "telegram_link_codes"
    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    staff_id: Mapped[str] = mapped_column(ForeignKey("staff.staff_id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class AuditRow(Base):
    """Append-only audit trail (no UPDATE / DELETE paths exist in the code)."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(64), index=True)
    detail: Mapped[str] = mapped_column(Text, default="")


class Database:
    def __init__(self, url: str):
        kwargs: dict = {}
        is_sqlite = url.startswith("sqlite")
        if is_sqlite and ":memory:" in url:
            # Shared connection: only safe for sequential use.
            kwargs = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}}
        self.engine: AsyncEngine = create_async_engine(url, **kwargs)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)
        if is_sqlite:
            event.listen(self.engine.sync_engine, "connect", _sqlite_pragmas)

    async def create_schema(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(_add_missing_columns)

    async def dispose(self) -> None:
        await self.engine.dispose()


# Columns added after a database may already exist. create_all never alters an existing table and there are no
# migrations yet (Alembic is planned), so these are added here: nullable, additive only, idempotent.
_ADDED_COLUMNS: Dict[str, Dict[str, str]] = {"bookings": {"contact_name": "VARCHAR(100)"}}


def _add_missing_columns(conn: Any) -> None:
    inspector = inspect(conn)
    for table, columns in _ADDED_COLUMNS.items():
        present = {c["name"] for c in inspector.get_columns(table)}
        for name, ddl in columns.items():
            if name not in present:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))   # constants only


def _sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.execute("PRAGMA journal_mode=WAL")       # readers do not block writers
    cur.close()


__all__ = ["Base", "Database", "BookingRow", "AlertRow", "AlertEventRow", "StaffRow", "UserRow",
           "AuditRow"]
