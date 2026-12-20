"""Unit tests for the pure slot engine and Asia/Kathmandu timezone helpers."""

from datetime import date, datetime, time, timedelta, timezone

import pytest

from backend.slot_engine import (
    KATHMANDU_TZ,
    ExistingBooking,
    TimeWindow,
    WorkingHoursRule,
    combine_local_utc,
    compute_available_slots,
    ensure_utc,
    format_slot_label,
    has_booking_conflict,
    local_day_bounds_utc,
    to_local,
    to_utc,
)

# Monday 2026-12-21, Saturday 2026-12-26, Sunday 2026-12-27
MON = date(2026, 12, 21)
SAT = date(2026, 12, 26)
SUN = date(2026, 12, 27)


def sample_hours() -> dict[int, WorkingHoursRule]:
    """Sun-Fri 10:00-19:00 with 13:00-14:00 lunch break; Saturday closed."""
    lunch = (TimeWindow(start=time(13, 0), end=time(14, 0)),)
    rules: dict[int, WorkingHoursRule] = {}
    for weekday in range(7):
        if weekday == 5:  # Saturday
            rules[weekday] = WorkingHoursRule(weekday=weekday, is_closed=True)
        else:
            rules[weekday] = WorkingHoursRule(
                weekday=weekday,
                is_closed=False,
                open_time=time(10, 0),
                close_time=time(19, 0),
                breaks=lunch,
            )
    return rules


def test_kathmandu_conversion_10am_is_0415_utc():
    utc_dt = combine_local_utc(MON, time(10, 0))
    assert utc_dt == datetime(2026, 12, 21, 4, 15, tzinfo=timezone.utc)
    local_dt = to_local(utc_dt)
    assert local_dt.tzinfo == KATHMANDU_TZ
    assert local_dt.hour == 10 and local_dt.minute == 0
    assert local_dt.utcoffset() == timedelta(hours=5, minutes=45)


def test_to_utc_and_to_local_reject_naive_datetimes():
    naive = datetime(2026, 12, 21, 10, 0)
    with pytest.raises(ValueError):
        to_utc(naive)
    with pytest.raises(ValueError):
        to_local(naive)


def test_ensure_utc_attaches_utc_to_naive_db_datetime():
    naive = datetime(2026, 12, 21, 4, 15)
    assert ensure_utc(naive) == datetime(2026, 12, 21, 4, 15, tzinfo=timezone.utc)


def test_local_day_bounds_utc_matches_kathmandu_midnight():
    start_utc, end_utc = local_day_bounds_utc(MON)
    assert start_utc == datetime(2026, 12, 20, 18, 15, tzinfo=timezone.utc)
    assert end_utc == datetime(2026, 12, 21, 18, 15, tzinfo=timezone.utc)


def test_saturday_closed_returns_empty():
    slots = compute_available_slots(SAT, 30, sample_hours())
    assert slots == []


def test_sunday_open_returns_slots():
    slots = compute_available_slots(SUN, 60, sample_hours(), slot_step_minutes=60)
    # 10,11,12 (3 morning) + 14,15,16,17,18 (5 afternoon) = 8
    assert [s.label for s in slots] == [
        "10:00 AM",
        "11:00 AM",
        "12:00 PM",
        "2:00 PM",
        "3:00 PM",
        "4:00 PM",
        "5:00 PM",
        "6:00 PM",
    ]


def test_missing_weekday_rule_returns_empty():
    slots = compute_available_slots(MON, 30, {})
    assert slots == []


def test_blocked_full_date_returns_empty():
    slots = compute_available_slots(MON, 30, sample_hours(), blocked_dates={MON})
    assert slots == []


def test_slot_ending_exactly_at_closing_time_is_included():
    rules = {
        0: WorkingHoursRule(weekday=0, is_closed=False, open_time=time(10, 0), close_time=time(11, 0))
    }
    slots = compute_available_slots(MON, 30, rules, slot_step_minutes=30, buffer_minutes=10)
    assert [s.label for s in slots] == ["10:00 AM", "10:30 AM"]
    assert slots[-1].end_local.time() == time(11, 0)


def test_slot_exceeding_closing_time_is_excluded():
    rules = {
        0: WorkingHoursRule(weekday=0, is_closed=False, open_time=time(10, 0), close_time=time(11, 0))
    }
    slots = compute_available_slots(MON, 45, rules, slot_step_minutes=15)
    # 10:00->10:45 ok, 10:15->11:00 ok, 10:30->11:15 excluded
    assert [s.label for s in slots] == ["10:00 AM", "10:15 AM"]


def test_lunch_break_excludes_overlapping_slots_but_allows_touching_boundary():
    slots = compute_available_slots(MON, 30, sample_hours(), slot_step_minutes=30)
    labels = [s.label for s in slots]
    assert "12:30 PM" in labels  # 12:30 - 13:00 ends right at lunch start
    assert "1:00 PM" not in labels
    assert "1:30 PM" not in labels
    assert "2:00 PM" in labels  # 14:00 - 14:30 starts right at lunch end


def test_slot_straddling_lunch_break_is_excluded():
    slots = compute_available_slots(MON, 45, sample_hours(), slot_step_minutes=15)
    labels = [s.label for s in slots]
    assert "12:15 PM" in labels  # 12:15 - 13:00
    assert "12:30 PM" not in labels  # 12:30 - 13:15 overlaps lunch
    assert "1:45 PM" not in labels  # 13:45 - 14:30 overlaps lunch
    assert "2:00 PM" in labels


def test_existing_booking_blocks_overlap_and_buffer_after():
    booking = ExistingBooking(
        start_at_utc=combine_local_utc(MON, time(10, 30)),
        end_at_utc=combine_local_utc(MON, time(11, 0)),
    )
    rules = {
        0: WorkingHoursRule(weekday=0, is_closed=False, open_time=time(10, 0), close_time=time(12, 0))
    }
    slots = compute_available_slots(
        MON,
        30,
        rules,
        buffer_minutes=10,
        slot_step_minutes=15,
        existing_bookings=[booking],
    )
    labels = [s.label for s in slots]
    # 10:00->10:30 fails 10m buffer before 10:30; 11:00->11:30 fails 10m buffer after 11:00
    assert "10:00 AM" not in labels
    assert "10:30 AM" not in labels
    assert "11:00 AM" not in labels
    assert labels == ["11:15 AM", "11:30 AM"]


def test_exact_buffer_gap_before_and_after_is_allowed():
    booking = ExistingBooking(
        start_at_utc=combine_local_utc(MON, time(11, 0)),
        end_at_utc=combine_local_utc(MON, time(11, 30)),
    )
    rules = {
        0: WorkingHoursRule(weekday=0, is_closed=False, open_time=time(10, 0), close_time=time(13, 0))
    }
    slots = compute_available_slots(
        MON,
        30,
        rules,
        buffer_minutes=15,
        slot_step_minutes=15,
        existing_bookings=[booking],
    )
    labels = [s.label for s in slots]
    # 10:15->10:45 (+15m = 11:00) allowed; 10:30->11:00 excluded
    assert "10:15 AM" in labels
    assert "10:30 AM" not in labels
    # 11:45->12:15 (11:30 + 15m = 11:45) allowed; 11:30->12:00 excluded
    assert "11:30 AM" not in labels
    assert "11:45 AM" in labels


def test_cancelled_booking_does_not_block_slot():
    cancelled = ExistingBooking(
        start_at_utc=combine_local_utc(MON, time(10, 0)),
        end_at_utc=combine_local_utc(MON, time(11, 0)),
        status="cancelled",
    )
    rules = {
        0: WorkingHoursRule(weekday=0, is_closed=False, open_time=time(10, 0), close_time=time(11, 0))
    }
    slots = compute_available_slots(MON, 30, rules, slot_step_minutes=30, existing_bookings=[cancelled])
    assert [s.label for s in slots] == ["10:00 AM", "10:30 AM"]


def test_past_slots_today_are_excluded_using_kathmandu_time():
    now_utc = combine_local_utc(MON, time(15, 0))  # 09:15 UTC
    slots = compute_available_slots(
        MON,
        30,
        sample_hours(),
        slot_step_minutes=30,
        now_utc=now_utc,
    )
    labels = [s.label for s in slots]
    assert "3:00 PM" not in labels  # starts right at "now"
    assert labels[0] == "3:30 PM"


def test_past_date_returns_empty_when_now_is_later():
    now_utc = combine_local_utc(date(2026, 12, 22), time(9, 0))
    slots = compute_available_slots(MON, 30, sample_hours(), now_utc=now_utc)
    assert slots == []


def test_fully_booked_day_returns_empty():
    all_day = ExistingBooking(
        start_at_utc=combine_local_utc(MON, time(10, 0)),
        end_at_utc=combine_local_utc(MON, time(19, 0)),
    )
    slots = compute_available_slots(MON, 30, sample_hours(), existing_bookings=[all_day])
    assert slots == []


def test_invalid_durations_or_buffer_raise_value_error():
    with pytest.raises(ValueError):
        compute_available_slots(MON, 0, sample_hours())
    with pytest.raises(ValueError):
        compute_available_slots(MON, 30, sample_hours(), buffer_minutes=-5)
    with pytest.raises(ValueError):
        compute_available_slots(MON, 30, sample_hours(), slot_step_minutes=0)


def test_multiple_break_windows_are_respected():
    rules = {
        0: WorkingHoursRule(
            weekday=0,
            is_closed=False,
            open_time=time(10, 0),
            close_time=time(16, 0),
            breaks=(
                TimeWindow(time(11, 0), time(11, 30)),
                TimeWindow(time(13, 0), time(14, 0)),
            ),
        )
    }
    slots = compute_available_slots(MON, 30, rules, slot_step_minutes=30)
    labels = [s.label for s in slots]
    assert "11:00 AM" not in labels
    assert "1:00 PM" not in labels
    assert "1:30 PM" not in labels
    assert "10:30 AM" in labels
    assert "11:30 AM" in labels


def test_has_booking_conflict_helper_handles_naive_db_times():
    b_start = datetime(2026, 12, 21, 4, 15)  # 10:00 NPT (naive UTC)
    b_end = datetime(2026, 12, 21, 4, 45)  # 10:30 NPT
    existing = [ExistingBooking(start_at_utc=b_start, end_at_utc=b_end)]
    cand_start = datetime(2026, 12, 21, 4, 50, tzinfo=timezone.utc)  # 10:35 NPT
    cand_end = datetime(2026, 12, 21, 5, 20, tzinfo=timezone.utc)
    assert has_booking_conflict(cand_start, cand_end, existing, buffer_minutes=10) is True
    assert has_booking_conflict(cand_start, cand_end, existing, buffer_minutes=5) is False


def test_format_slot_label_midnight_and_noon():
    assert format_slot_label(datetime(2026, 12, 21, 0, 5, tzinfo=KATHMANDU_TZ)) == "12:05 AM"
    assert format_slot_label(datetime(2026, 12, 21, 12, 0, tzinfo=KATHMANDU_TZ)) == "12:00 PM"
    assert format_slot_label(datetime(2026, 12, 21, 14, 30, tzinfo=KATHMANDU_TZ)) == "2:30 PM"
