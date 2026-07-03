"""Expand weekly availability rules into candidate 30-minute slot instants.

Wall-clock is used only to *enumerate* candidate starts; each start is materialized to a
UTC instant (dropping spring-forward gaps), and a slot's end is ``start + 30 real
minutes`` (instant arithmetic). Slots from multiple rules on the same day are
de-duplicated by start instant.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .models import BookableSlotsRequest
from .timezone import materialize

SLOT_MINUTES = 30


@dataclass(frozen=True, slots=True)
class CandidateSlot:
    """A 30-minute slot as a pair of UTC instants."""

    start: datetime
    end: datetime


def _dates_in_range(first: date, last: date) -> Iterator[date]:
    """Yield each calendar date from ``first`` to ``last`` inclusive."""
    current = first
    while current <= last:
        yield current
        current += timedelta(days=1)


def expand_availability(request: BookableSlotsRequest) -> list[CandidateSlot]:
    """Return all candidate slots the availability rules produce over the query range.

    Order is not guaranteed; the service sorts. Duplicate start instants (from
    overlapping rules) appear once.
    """
    tz = request.tzinfo
    seen: set[datetime] = set()
    candidates: list[CandidateSlot] = []

    for day in _dates_in_range(request.query_range.from_, request.query_range.to):
        weekday = day.weekday()
        for rule in request.availability:
            if rule.day_of_week.weekday_index != weekday:
                continue
            # Enumerate wall-clock starts where a full 30 minutes fits before rule.end.
            last_start = rule.end_minutes - SLOT_MINUTES
            for start_minutes in range(rule.start_minutes, last_start + 1, SLOT_MINUTES):
                hour, minute = divmod(start_minutes, 60)
                start_instant = materialize(day, hour, minute, tz)
                if start_instant is None:
                    continue  # nonexistent wall-clock time (spring-forward gap)
                if start_instant in seen:
                    continue
                seen.add(start_instant)
                candidates.append(
                    CandidateSlot(start_instant, start_instant + timedelta(minutes=SLOT_MINUTES))
                )

    return candidates
