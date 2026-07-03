"""End-to-end service tests (U5): the sample scenario and conflict removal."""

from __future__ import annotations

from bookable_slots import BookableSlotsRequest, get_bookable_slots


def _request(bookings: list[dict[str, str]]) -> dict[str, object]:
    return {
        "teacher_id": "t_001",
        "timezone": "Europe/Chisinau",
        "availability": [
            {"rule": "weekly", "day_of_week": "monday", "start": "09:00", "end": "12:00"}
        ],
        "bookings": bookings,
        "query_range": {"from": "2026-06-01", "to": "2026-06-07"},
    }


def _local_starts(bookings: list[dict[str, str]]) -> list[str]:
    return [s.start_local[11:16] for s in get_bookable_slots(_request(bookings))]


def test_sample_scenario_returns_remaining_five_slots() -> None:
    # The corrected brief sample: 09:00 slot is booked.
    slots = get_bookable_slots(
        _request([{"start": "2026-06-01T09:00:00+03:00", "end": "2026-06-01T09:30:00+03:00"}])
    )
    assert [s.start_local for s in slots] == [
        "2026-06-01T09:30:00+03:00",
        "2026-06-01T10:00:00+03:00",
        "2026-06-01T10:30:00+03:00",
        "2026-06-01T11:00:00+03:00",
        "2026-06-01T11:30:00+03:00",
    ]
    assert slots[0].start_utc == "2026-06-01T06:30:00Z"
    assert slots[0].end_utc == "2026-06-01T07:00:00Z"


def test_naive_booking_interpreted_in_teacher_timezone() -> None:
    # The brief's original sample: naive 09:00-09:30 is interpreted as Chisinau-local
    # and must remove the 09:00 slot, matching the brief's stated expected behavior.
    starts = _local_starts(
        [{"start": "2026-06-01T09:00:00", "end": "2026-06-01T09:30:00"}]
    )
    assert starts == ["09:30", "10:00", "10:30", "11:00", "11:30"]


def test_naive_and_offset_aware_bookings_agree() -> None:
    naive = _local_starts([{"start": "2026-06-01T09:00:00", "end": "2026-06-01T09:30:00"}])
    aware = _local_starts(
        [{"start": "2026-06-01T09:00:00+03:00", "end": "2026-06-01T09:30:00+03:00"}]
    )
    assert naive == aware


def test_no_bookings_returns_all_six_slots() -> None:
    assert _local_starts([]) == ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]


def test_misaligned_booking_removes_both_overlapped_slots() -> None:
    # 09:15-09:45 overlaps the 09:00 and 09:30 slots.
    starts = _local_starts(
        [{"start": "2026-06-01T09:15:00+03:00", "end": "2026-06-01T09:45:00+03:00"}]
    )
    assert starts == ["10:00", "10:30", "11:00", "11:30"]


def test_exact_boundary_booking_removes_only_that_slot() -> None:
    starts = _local_starts(
        [{"start": "2026-06-01T09:00:00+03:00", "end": "2026-06-01T09:30:00+03:00"}]
    )
    assert "09:00" not in starts
    assert "09:30" in starts


def test_booking_spanning_multiple_slots_removes_all_of_them() -> None:
    starts = _local_starts(
        [{"start": "2026-06-01T09:00:00+03:00", "end": "2026-06-01T10:30:00+03:00"}]
    )
    assert starts == ["10:30", "11:00", "11:30"]


def test_zero_duration_booking_at_boundary_removes_nothing() -> None:
    starts = _local_starts(
        [{"start": "2026-06-01T09:00:00+03:00", "end": "2026-06-01T09:00:00+03:00"}]
    )
    assert starts == ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]


def test_zero_duration_booking_inside_a_slot_removes_nothing() -> None:
    # An empty [t, t) interval intersects nothing, even mid-slot (10:15 is inside 10:00-10:30).
    starts = _local_starts(
        [{"start": "2026-06-01T10:15:00+03:00", "end": "2026-06-01T10:15:00+03:00"}]
    )
    assert starts == ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]


def test_booking_outside_availability_has_no_effect() -> None:
    starts = _local_starts(
        [{"start": "2026-06-01T15:00:00+03:00", "end": "2026-06-01T16:00:00+03:00"}]
    )
    assert len(starts) == 6


def test_booking_in_a_different_offset_still_compares_correctly() -> None:
    # 06:30Z == 09:30+03:00 -> should remove the 09:30 slot even though expressed as Z.
    starts = _local_starts(
        [{"start": "2026-06-01T06:30:00Z", "end": "2026-06-01T07:00:00Z"}]
    )
    assert "09:30" not in starts
    assert "09:00" in starts


def test_output_is_sorted_and_deduplicated_across_multiple_rules() -> None:
    req = {
        "teacher_id": "t_001",
        "timezone": "Europe/Chisinau",
        "availability": [
            {"rule": "weekly", "day_of_week": "monday", "start": "10:00", "end": "12:00"},
            {"rule": "weekly", "day_of_week": "monday", "start": "09:00", "end": "11:00"},
        ],
        "bookings": [],
        "query_range": {"from": "2026-06-01", "to": "2026-06-01"},
    }
    slots = get_bookable_slots(req)
    utcs = [s.start_utc for s in slots]
    assert utcs == sorted(utcs)
    assert len(utcs) == len(set(utcs)) == 6


def test_empty_availability_returns_empty_list() -> None:
    req: dict[str, object] = {
        "teacher_id": "t_001",
        "timezone": "Europe/Chisinau",
        "availability": [],
        "bookings": [],
        "query_range": {"from": "2026-06-01", "to": "2026-06-07"},
    }
    assert get_bookable_slots(req) == []


def test_accepts_prevalidated_request_object() -> None:
    req = BookableSlotsRequest.model_validate(_request([]))
    assert len(get_bookable_slots(req)) == 6
