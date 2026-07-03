"""Validation tests for the I/O boundary (U2)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from bookable_slots.models import (
    AvailabilityRule,
    BookableSlotsRequest,
    Booking,
    DayOfWeek,
    QueryRange,
)


def _rule(start: str = "09:00", end: str = "12:00") -> dict[str, str]:
    return {"rule": "weekly", "day_of_week": "monday", "start": start, "end": end}


def _base_request(**overrides: object) -> dict[str, object]:
    req: dict[str, object] = {
        "teacher_id": "t_001",
        "timezone": "Europe/Chisinau",
        "availability": [_rule()],
        "bookings": [],
        "query_range": {"from": "2026-06-01", "to": "2026-06-07"},
    }
    req.update(overrides)
    return req


# --- Booking: offset-aware used as-is, naive accepted (interpreted in teacher tz) ---

def test_naive_booking_is_accepted_and_stays_naive() -> None:
    b = Booking(start="2026-06-01T09:00:00", end="2026-06-01T09:30:00")
    assert b.start.tzinfo is None


def test_offset_aware_booking_parses() -> None:
    b = Booking(start="2026-06-01T09:00:00+03:00", end="2026-06-01T09:30:00+03:00")
    assert b.start.utcoffset() is not None


def test_zulu_booking_parses_to_utc() -> None:
    b = Booking(start="2026-06-01T09:00:00Z", end="2026-06-01T09:30:00Z")
    assert b.start.utcoffset() == timedelta(0)


def test_mixed_awareness_booking_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Booking(start="2026-06-01T09:00:00", end="2026-06-01T09:30:00+03:00")


def test_booking_start_after_end_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Booking(start="2026-06-01T10:00:00Z", end="2026-06-01T09:00:00Z")


# --- AvailabilityRule geometry (Success criterion 7) ---

@pytest.mark.parametrize("start,end", [("12:00", "09:00"), ("10:00", "10:00")])
def test_rule_start_not_before_end_is_rejected(start: str, end: str) -> None:
    with pytest.raises(ValidationError):
        AvailabilityRule(**_rule(start, end))


def test_midnight_crossing_rule_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AvailabilityRule(**_rule("22:00", "02:00"))


@pytest.mark.parametrize("value", ["24:00", "9:00", "25:00", "09:60", "0900", ""])
def test_malformed_hhmm_is_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        AvailabilityRule(**_rule(value, "23:00"))


def test_valid_rule_exposes_minutes() -> None:
    rule = AvailabilityRule(**_rule("09:00", "12:00"))
    assert (rule.start_minutes, rule.end_minutes) == (540, 720)


def test_unknown_day_of_week_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AvailabilityRule(rule="weekly", day_of_week="funday", start="09:00", end="10:00")


def test_day_of_week_index_matches_python_weekday() -> None:
    assert DayOfWeek.monday.weekday_index == 0
    assert DayOfWeek.sunday.weekday_index == 6


# --- QueryRange: timezone-less dates accepted (Success criterion 6) ---

def test_query_range_accepts_bare_dates() -> None:
    qr = QueryRange(**{"from": "2026-06-01", "to": "2026-06-07"})
    assert qr.from_ == date(2026, 6, 1)
    assert qr.to == date(2026, 6, 7)


def test_query_range_from_after_to_is_rejected() -> None:
    with pytest.raises(ValidationError):
        QueryRange(**{"from": "2026-06-08", "to": "2026-06-01"})


# --- Timezone validation ---

def test_unknown_timezone_is_rejected() -> None:
    with pytest.raises(ValidationError):
        BookableSlotsRequest(**_base_request(timezone="Europe/Nowhere"))


def test_valid_request_exposes_tzinfo() -> None:
    req = BookableSlotsRequest(**_base_request())
    assert str(req.tzinfo) == "Europe/Chisinau"
