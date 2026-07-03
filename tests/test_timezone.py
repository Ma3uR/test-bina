"""Unit tests for the timezone/DST engine (U3).

Europe/Chisinau 2026 transitions (verified against tzdata):
- spring-forward 2026-03-29: local 02:00 -> 03:00 (02:00-02:59 do not exist)
- fall-back      2026-10-25: local 03:00 -> 02:00 (02:00-02:59 occur twice)
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from bookable_slots.timezone import materialize, to_local_iso, to_utc_iso

TZ = ZoneInfo("Europe/Chisinau")


def test_winter_wall_clock_maps_to_utc_plus_2() -> None:
    assert materialize(date(2026, 1, 5), 9, 0, TZ) == datetime(2026, 1, 5, 7, 0, tzinfo=UTC)


def test_summer_wall_clock_maps_to_utc_plus_3() -> None:
    assert materialize(date(2026, 6, 1), 9, 0, TZ) == datetime(2026, 6, 1, 6, 0, tzinfo=UTC)


def test_spring_forward_gap_time_returns_none() -> None:
    # 02:30 local does not exist on the spring-forward day.
    assert materialize(date(2026, 3, 29), 2, 30, TZ) is None


def test_time_just_after_spring_gap_materializes() -> None:
    assert materialize(date(2026, 3, 29), 3, 30, TZ) == datetime(2026, 3, 29, 0, 30, tzinfo=UTC)


def test_fall_back_ambiguous_time_uses_earlier_occurrence() -> None:
    # 02:30 local occurs twice; fold=0 selects the earlier instant (summer offset +3).
    assert materialize(date(2026, 10, 25), 2, 30, TZ) == datetime(
        2026, 10, 24, 23, 30, tzinfo=UTC
    )


def test_to_local_iso_carries_correct_offset_each_side_of_transition() -> None:
    assert to_local_iso(datetime(2026, 6, 1, 6, 0, tzinfo=UTC), TZ).endswith("+03:00")
    assert to_local_iso(datetime(2026, 1, 5, 7, 0, tzinfo=UTC), TZ).endswith("+02:00")


def test_to_utc_iso_uses_z_suffix() -> None:
    assert to_utc_iso(datetime(2026, 6, 1, 6, 0, tzinfo=UTC)) == "2026-06-01T06:00:00Z"


def test_non_transition_day_preserves_30_minute_spacing() -> None:
    a = materialize(date(2026, 6, 1), 9, 0, TZ)
    b = materialize(date(2026, 6, 1), 9, 30, TZ)
    assert a is not None and b is not None
    assert (b - a).total_seconds() == 30 * 60
