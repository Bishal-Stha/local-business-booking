"""SQLAlchemy ORM models for the local business booking system."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BusinessSetting(Base):
    """Single-row configuration for the sample business."""

    __tablename__ = "business_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    tagline: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kathmandu")
    whatsapp_number: Mapped[str] = mapped_column(String(24), nullable=False, default="9779800000000")
    buffer_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    slot_step_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )


class Service(Base):
    """Bookable service offered by the business."""

    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_services_duration_positive"),
        CheckConstraint("price_npr >= 0", name="ck_services_price_nonnegative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    price_npr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    bookings: Mapped[list["Booking"]] = relationship(back_populates="service")


class WorkingHours(Base):
    """Weekly operating schedule using Python weekday numbering (0=Mon .. 5=Sat, 6=Sun)."""

    __tablename__ = "working_hours"
    __table_args__ = (
        CheckConstraint("weekday >= 0 AND weekday <= 6", name="ck_working_hours_weekday_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    open_time: Mapped[str | None] = mapped_column(String(5), nullable=True)  # "HH:MM"
    close_time: Mapped[str | None] = mapped_column(String(5), nullable=True)  # "HH:MM"
    break_start: Mapped[str | None] = mapped_column(String(5), nullable=True)  # "HH:MM"
    break_end: Mapped[str | None] = mapped_column(String(5), nullable=True)  # "HH:MM"


class BlockedDate(Base):
    """Full-day holiday or owner-blocked date (calendar date in business timezone)."""

    __tablename__ = "blocked_dates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    blocked_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    reason: Mapped[str] = mapped_column(String(200), nullable=False, default="Closed")
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class Booking(Base):
    """Customer appointment stored in UTC.

    A partial unique index on ``(resource_id, start_at_utc)`` where
    ``status = 'confirmed'`` makes double-booking the exact same slot
    impossible at the database level while preserving cancelled rows as
    history and allowing cancelled slots to be booked again.
    """

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("status IN ('confirmed', 'cancelled')", name="ck_bookings_status_valid"),
        CheckConstraint("end_at_utc > start_at_utc", name="ck_bookings_time_order"),
        Index(
            "uq_bookings_resource_start_confirmed",
            "resource_id",
            "start_at_utc",
            unique=True,
            sqlite_where=text("status = 'confirmed'"),
            postgresql_where=text("status = 'confirmed'"),
        ),
        Index("ix_bookings_resource_start", "resource_id", "start_at_utc"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    service_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("services.id", ondelete="RESTRICT"), nullable=False
    )
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    start_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="confirmed")
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    cancelled_at_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    service: Mapped[Service] = relationship(back_populates="bookings")


class AdminUser(Base):
    """Owner/admin login record with Argon2id password hash."""

    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Sample Owner")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
