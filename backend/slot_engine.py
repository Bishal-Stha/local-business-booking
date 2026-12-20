"""Pure time-slot calculation engine with Asia/Kathmandu timezone helpers.

Weekday convention follows Python's ``date.weekday()``:
0=Monday, 1=Tuesday, 2=Wednesday, 3=Thursday, 4=Friday, 5=Saturday, 6=Sunday.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo

KATHMANDU_TZ = ZoneInfo("Asia/Kathmandu")


@dataclass(frozen=True)
class TimeWindow:
    """A local wall-clock window such as a lunch break (start inclusive, end exclusive)."""

    start: time
    end: time


@dataclass(frozen=True)
class WorkingHoursRule:
    """Daily operating hours for a single weekday (0=Monday .. 6=Sunday)."""

    weekday: int
    is_closed: bool
    open_time: time | None = None
    close_time: time | None = None
    breaks: tuple[TimeWindow, ...] = ()


@dataclass(frozen=True)
class ExistingBooking:
    """Minimal booking interval stored in UTC."""

    start_at_utc: datetime
    end_at_utc: datetime
    status: str = "confirmed"


@dataclass(frozen=True)
class Slot:
    """Available bookable slot carrying both UTC storage and local display times."""

    start_at_utc: datetime
    end_at_utc: datetime
    start_local: datetime
    end_local: datetime
    label: str


def ensure_utc(dt: datetime) -> datetime:
    """Return a timezone-aware UTC datetime.

    SQLite strips timezone info on read, so naive datetimes read back from
    UTC columns are treated as UTC.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_utc(dt: datetime) -> datetime:
    """Convert an aware datetime to UTC, rejecting naive inputs."""
    if dt.tzinfo is None:
        raise ValueError("Expected a timezone-aware datetime")
    return dt.astimezone(timezone.utc)


def to_local(dt: datetime, tz: ZoneInfo = KATHMANDU_TZ) -> datetime:
    """Convert an aware datetime to the target local timezone (default Asia/Kathmandu)."""
    if dt.tzinfo is None:
        raise ValueError("Expected a timezone-aware datetime")
    return dt.astimezone(tz)


def combine_local_utc(
    target_date: date,
    wall_time: time,
    tz: ZoneInfo = KATHMANDU_TZ,
) -> datetime:
    """Combine a local calendar date and wall-clock time, returning UTC."""
    local_dt = datetime.combine(target_date, wall_time, tzinfo=tz)
    return local_dt.astimezone(timezone.utc)


def local_day_bounds_utc(
    target_date: date,
    tz: ZoneInfo = KATHMANDU_TZ,
) -> tuple[datetime, datetime]:
    """Return [start_of_day_utc, next_day_start_utc) for a local calendar date."""
    start_local = datetime.combine(target_date, time.min, tzinfo=tz)
    end_local = datetime.combine(target_date + timedelta(days=1), time.min, tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def format_slot_label(start_local: datetime) -> str:
    """Format a local slot time like '10:00 AM' or '2:15 PM'."""
    hour = start_local.hour % 12 or 12
    suffix = "AM" if start_local.hour < 12 else "PM"
    return f"{hour}:{start_local.minute:02d} {suffix}"


def intervals_overlap(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
) -> bool:
    """Return True if two half-open intervals [start_a, end_a) and [start_b, end_b) overlap."""
    return start_a < end_b and end_a > start_b


def has_booking_conflict(
    candidate_start_utc: datetime,
    candidate_end_utc: datetime,
    existing_bookings: Iterable[ExistingBooking],
    buffer_minutes: int = 0,
) -> bool:
    """Check whether a candidate slot conflicts with any confirmed booking + buffer.

    Turnaround buffer applies symmetrically between adjacent bookings:
    a new booking conflicts if ``[c_start, c_end + buffer)`` overlaps
    ``[b_start, b_end + buffer)``.
    """
    if buffer_minutes < 0:
        raise ValueError("buffer_minutes must be non-negative")

    buffer_delta = timedelta(minutes=buffer_minutes)
    c_start = ensure_utc(candidate_start_utc)
    c_end_buffered = ensure_utc(candidate_end_utc) + buffer_delta

    for booking in existing_bookings:
        if booking.status != "confirmed":
            continue
        b_start = ensure_utc(booking.start_at_utc)
        b_end_buffered = ensure_utc(booking.end_at_utc) + buffer_delta
        if intervals_overlap(c_start, c_end_buffered, b_start, b_end_buffered):
            return True
    return False


def _normalize_hours(
    working_hours: Mapping[int, WorkingHoursRule] | Sequence[WorkingHoursRule],
) -> dict[int, WorkingHoursRule]:
    if isinstance(working_hours, Mapping):
        return dict(working_hours)
    return {rule.weekday: rule for rule in working_hours}


def compute_available_slots(
    target_date: date,
    service_duration_minutes: int,
    working_hours: Mapping[int, WorkingHoursRule] | Sequence[WorkingHoursRule],
    *,
    buffer_minutes: int = 0,
    slot_step_minutes: int = 15,
    blocked_dates: Iterable[date] = (),
    existing_bookings: Iterable[ExistingBooking] = (),
    now_utc: datetime | None = None,
    tz: ZoneInfo = KATHMANDU_TZ,
) -> list[Slot]:
    """Compute all bookable slots for a given local date.

    All boundary checks (closing time, lunch breaks, existing bookings + buffer,
    blocked dates, and past slots today) are evaluated deterministically without
    any I/O.
    """
    if service_duration_minutes <= 0:
        raise ValueError("service_duration_minutes must be positive")
    if buffer_minutes < 0:
        raise ValueError("buffer_minutes must be non-negative")
    if slot_step_minutes <= 0:
        raise ValueError("slot_step_minutes must be positive")

    blocked_set = set(blocked_dates)
    if target_date in blocked_set:
        return []

    hours_by_day = _normalize_hours(working_hours)
    rule = hours_by_day.get(target_date.weekday())
    if rule is None or rule.is_closed or rule.open_time is None or rule.close_time is None:
        return []

    open_utc = combine_local_utc(target_date, rule.open_time, tz=tz)
    close_utc = combine_local_utc(target_date, rule.close_time, tz=tz)
    if close_utc <= open_utc:
        return []

    break_intervals = [
        (
            combine_local_utc(target_date, brk.start, tz=tz),
            combine_local_utc(target_date, brk.end, tz=tz),
        )
        for brk in rule.breaks
        if brk.end > brk.start
    ]

    confirmed_bookings = [
        ExistingBooking(
            start_at_utc=ensure_utc(b.start_at_utc),
            end_at_utc=ensure_utc(b.end_at_utc),
            status=b.status,
        )
        for b in existing_bookings
        if b.status == "confirmed"
    ]

    now_norm = ensure_utc(now_utc) if now_utc is not None else None
    duration_delta = timedelta(minutes=service_duration_minutes)
    step_delta = timedelta(minutes=slot_step_minutes)

    slots: list[Slot] = []
    candidate_start = open_utc
    while candidate_start + duration_delta <= close_utc:
        candidate_end = candidate_start + duration_delta

        # 1. Exclude slots that have already started (or are right at "now").
        if now_norm is not None and candidate_start <= now_norm:
            candidate_start += step_delta
            continue

        # 2. Exclude slots that overlap any break window (e.g. lunch).
        hits_break = any(
            intervals_overlap(candidate_start, candidate_end, b_start, b_end)
            for b_start, b_end in break_intervals
        )
        if hits_break:
            candidate_start += step_delta
            continue

        # 3. Exclude slots conflicting with confirmed bookings (including turnaround buffer).
        if has_booking_conflict(
            candidate_start,
            candidate_end,
            confirmed_bookings,
            buffer_minutes=buffer_minutes,
        ):
            candidate_start += step_delta
            continue

        start_local = candidate_start.astimezone(tz)
        end_local = candidate_end.astimezone(tz)
        slots.append(
            Slot(
                start_at_utc=candidate_start,
                end_at_utc=candidate_end,
                start_local=start_local,
                end_local=end_local,
                label=format_slot_label(start_local),
            )
        )
        candidate_start += step_delta

    return slots
