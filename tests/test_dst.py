"""End-to-end DST behavior over availability windows that span the transition (U5).

These are the load-bearing correctness cases: they assert the exact UTC instants of
slots on the spring-forward and fall-back days, not just counts.

Europe/Chisinau 2026: spring-forward 03-29 (02:00->03:00), fall-back 10-25 (03:00->02:00).
Both transitions fall on a Sunday, so the fixtures use a Sunday rule spanning 01:00-05:00.
"""

from __future__ import annotations

from bookable_slots import get_bookable_slots


def _request(day: str) -> dict[str, object]:
    return {
        "teacher_id": "t_001",
        "timezone": "Europe/Chisinau",
        "availability": [
            {"rule": "weekly", "day_of_week": "sunday", "start": "01:00", "end": "05:00"}
        ],
        "bookings": [],
        "query_range": {"from": day, "to": day},
    }


def test_spring_forward_drops_nonexistent_wall_times() -> None:
    slots = get_bookable_slots(_request("2026-03-29"))
    # 02:00 and 02:30 local do not exist -> 6 slots, not 8.
    assert [s.start_utc for s in slots] == [
        "2026-03-28T23:00:00Z",
        "2026-03-28T23:30:00Z",
        "2026-03-29T00:00:00Z",
        "2026-03-29T00:30:00Z",
        "2026-03-29T01:00:00Z",
        "2026-03-29T01:30:00Z",
    ]
    # No slot carries a 02:xx local label.
    assert not any(s.start_local[11:16] in {"02:00", "02:30"} for s in slots)


def test_fall_back_emits_one_slot_per_label_earlier_occurrence() -> None:
    slots = get_bookable_slots(_request("2026-10-25"))
    # One slot per wall-clock label (8), each repeated-hour label the earlier (+03:00) instant.
    assert [s.start_utc for s in slots] == [
        "2026-10-24T22:00:00Z",
        "2026-10-24T22:30:00Z",
        "2026-10-24T23:00:00Z",  # 02:00 local, earlier occurrence
        "2026-10-24T23:30:00Z",  # 02:30 local, earlier occurrence
        "2026-10-25T01:00:00Z",
        "2026-10-25T01:30:00Z",
        "2026-10-25T02:00:00Z",
        "2026-10-25T02:30:00Z",
    ]
    # The repeated 02:00 label appears exactly once, at the +03:00 (earlier) offset.
    two_am = [s.start_local for s in slots if s.start_local[11:16] == "02:00"]
    assert two_am == ["2026-10-25T02:00:00+03:00"]
