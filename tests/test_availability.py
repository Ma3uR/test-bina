"""Tests for rule expansion into candidate slots (U4)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from bookable_slots.availability import expand_availability
from bookable_slots.models import BookableSlotsRequest


def _request(rules: list[dict[str, str]], frm: str = "2026-06-01", to: str = "2026-06-07") -> (
    BookableSlotsRequest
):
    return BookableSlotsRequest(
        teacher_id="t_001",
        timezone="Europe/Chisinau",
        availability=rules,  # type: ignore[arg-type]
        bookings=[],
        query_range={"from": frm, "to": to},  # type: ignore[arg-type]
    )


def _rule(day: str = "monday", start: str = "09:00", end: str = "12:00") -> dict[str, str]:
    return {"rule": "weekly", "day_of_week": day, "start": start, "end": end}


def test_2026_06_01_is_a_monday() -> None:
    assert date(2026, 6, 1).weekday() == 0


def test_monday_rule_yields_six_summer_slots() -> None:
    slots = expand_availability(_request([_rule("monday", "09:00", "12:00")]))
    starts = sorted(s.start for s in slots)
    # Summer (UTC+3): 09:00 local == 06:00Z.
    assert starts == [
        datetime(2026, 6, 1, 6, 0, tzinfo=UTC),
        datetime(2026, 6, 1, 6, 30, tzinfo=UTC),
        datetime(2026, 6, 1, 7, 0, tzinfo=UTC),
        datetime(2026, 6, 1, 7, 30, tzinfo=UTC),
        datetime(2026, 6, 1, 8, 0, tzinfo=UTC),
        datetime(2026, 6, 1, 8, 30, tzinfo=UTC),
    ]
    assert all((s.end - s.start).total_seconds() == 1800 for s in slots)


def test_window_too_short_for_a_full_slot_yields_nothing() -> None:
    assert expand_availability(_request([_rule("monday", "09:00", "09:20")])) == []


def test_one_hour_window_yields_two_slots() -> None:
    slots = expand_availability(_request([_rule("monday", "09:00", "10:00")]))
    assert len(slots) == 2


def test_overlapping_rules_same_day_are_deduplicated() -> None:
    slots = expand_availability(
        _request([_rule("monday", "09:00", "11:00"), _rule("monday", "10:00", "12:00")])
    )
    starts = [s.start for s in slots]
    assert len(starts) == len(set(starts)) == 6


def test_weekday_with_no_matching_rule_yields_nothing() -> None:
    # Range is a single Tuesday; the rule is for Monday.
    assert expand_availability(_request([_rule("monday")], frm="2026-06-02", to="2026-06-02")) == []


def test_inclusive_to_includes_final_day() -> None:
    # 2026-06-07 is a Sunday; a Sunday rule with from==to==that day must produce slots.
    assert date(2026, 6, 7).weekday() == 6
    slots = expand_availability(
        _request([_rule("sunday", "09:00", "10:00")], frm="2026-06-07", to="2026-06-07")
    )
    assert len(slots) == 2
