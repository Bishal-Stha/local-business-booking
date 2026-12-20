"""Pydantic v2 request and response schemas with input validation."""

from __future__ import annotations

import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PHONE_ALLOWED_PATTERN = re.compile(r"^[+\d\s()\-]+$")


def validate_phone_number(value: str) -> str:
    """Validate and normalize customer phone numbers (10-15 digits)."""
    cleaned = value.strip()
    if not cleaned or not PHONE_ALLOWED_PATTERN.match(cleaned):
        raise ValueError("Phone number may only contain digits, spaces, +, -, or parentheses")
    digits = re.sub(r"\D+", "", cleaned)
    if len(digits) < 10 or len(digits) > 15:
        raise ValueError("Phone number must contain between 10 and 15 digits")
    return cleaned


class WorkingHoursOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    weekday: int
    is_closed: bool
    open_time: str | None = None
    close_time: str | None = None
    break_start: str | None = None
    break_end: str | None = None


class WorkingHoursItemIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    is_closed: bool = False
    open_time: str | None = None
    close_time: str | None = None
    break_start: str | None = None
    break_end: str | None = None

    @field_validator("open_time", "close_time", "break_start", "break_end")
    @classmethod
    def check_time_format(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not TIME_PATTERN.match(value):
            raise ValueError("Time must use 24-hour HH:MM format")
        return value

    @model_validator(mode="after")
    def check_window_order(self) -> "WorkingHoursItemIn":
        if not self.is_closed:
            if not self.open_time or not self.close_time:
                raise ValueError("Open days require both open_time and close_time")
            if self.close_time <= self.open_time:
                raise ValueError("close_time must be after open_time")
            if (self.break_start is None) != (self.break_end is None):
                raise ValueError("Both break_start and break_end are required when setting a break")
            if self.break_start and self.break_end and self.break_end <= self.break_start:
                raise ValueError("break_end must be after break_start")
        return self


class HoursUpdateRequest(BaseModel):
    hours: list[WorkingHoursItemIn] = Field(min_length=1, max_length=7)


class BlockedDateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    blocked_date: date
    reason: str
    created_at_utc: datetime


class BlockedDateCreate(BaseModel):
    blocked_date: date
    reason: str = Field(default="Holiday / Closed", min_length=1, max_length=200)


class BusinessOut(BaseModel):
    name: str
    tagline: str
    address: str
    timezone: str
    whatsapp_number: str
    buffer_minutes: int
    slot_step_minutes: int
    today_local: date
    is_sample: bool = True
    working_hours: list[WorkingHoursOut]
    blocked_dates: list[date]


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    duration_minutes: int
    price_npr: int
    is_active: bool


class ServiceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=300)
    duration_minutes: int = Field(gt=0, le=480)
    price_npr: int = Field(ge=0, le=1_000_000)
    is_active: bool = True


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    duration_minutes: int | None = Field(default=None, gt=0, le=480)
    price_npr: int | None = Field(default=None, ge=0, le=1_000_000)
    is_active: bool | None = None


class SlotOut(BaseModel):
    start_at_utc: datetime
    end_at_utc: datetime
    start_local: str
    end_local: str
    label: str


class AvailabilityOut(BaseModel):
    service_id: int
    service_name: str
    duration_minutes: int
    date: date
    timezone: str
    is_closed: bool
    is_blocked: bool
    block_reason: str | None = None
    slots: list[SlotOut]


class BookingCreate(BaseModel):
    service_id: int = Field(gt=0)
    start_at_utc: datetime
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(min_length=7, max_length=32)
    notes: str = Field(default="", max_length=500)

    @field_validator("customer_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Customer name must be at least 2 characters")
        return cleaned

    @field_validator("customer_phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return validate_phone_number(value)


class BookingOut(BaseModel):
    id: int
    reference_code: str
    resource_id: str
    service_id: int
    service_name: str
    duration_minutes: int
    price_npr: int
    customer_name: str
    customer_phone: str
    notes: str
    start_at_utc: datetime
    end_at_utc: datetime
    date_local: date
    time_label: str
    status: str
    created_at_utc: datetime
    cancelled_at_utc: datetime | None = None
    whatsapp_url: str | None = None


class AdminLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=200)


class AdminInfoOut(BaseModel):
    email: str
    full_name: str


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    admin: AdminInfoOut
