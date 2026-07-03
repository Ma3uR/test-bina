"""The public entry point: turn a request into free, bookable slots.

Orchestration only — it composes availability expansion (U4) and the timezone engine
(U3), then removes conflicts and formats output. All conflict math is in UTC-instant
space, so a booking expressed in any offset compares correctly.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .availability import CandidateSlot, expand_availability
from .models import BookableSlotsRequest, Slot
from .timezone import normalize_to_utc, to_local_iso, to_utc_iso


def _overlaps(slot: CandidateSlot, booking_start: datetime, booking_end: datetime) -> bool:
    """Half-open overlap: true if the slot intersects the booking by any amount.

    Both bounds are UTC instants. A zero-duration booking has empty extent and intersects
    nothing, so it never blocks a slot (even when its instant falls inside one).
    """
    if booking_start >= booking_end:
        return False
    return booking_start < slot.end and booking_end > slot.start


def get_bookable_slots(request: BookableSlotsRequest | dict[str, Any]) -> list[Slot]:
    """Return the free 30-minute slots a student could book, sorted by start instant.

    Accepts either a validated :class:`BookableSlotsRequest` or a raw mapping (which is
    validated here, raising :class:`pydantic.ValidationError` on bad input).
    """
    if not isinstance(request, BookableSlotsRequest):
        request = BookableSlotsRequest.model_validate(request)

    tz = request.tzinfo
    # Normalize bookings to UTC instants up front: offset-aware as-is, naive in teacher tz.
    bookings = [
        (normalize_to_utc(booking.start, tz), normalize_to_utc(booking.end, tz))
        for booking in request.bookings
    ]
    candidates = expand_availability(request)
    free = [
        candidate
        for candidate in candidates
        if not any(_overlaps(candidate, start, end) for start, end in bookings)
    ]
    free.sort(key=lambda candidate: candidate.start)

    return [
        Slot(
            start_utc=to_utc_iso(candidate.start),
            end_utc=to_utc_iso(candidate.end),
            start_local=to_local_iso(candidate.start, tz),
            end_local=to_local_iso(candidate.end, tz),
        )
        for candidate in free
    ]
