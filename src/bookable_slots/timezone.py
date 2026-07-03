"""Wall-clock <-> UTC-instant materialization with an explicit DST policy.

Converting a teacher-local wall-clock time to a UTC instant is not a total function
during DST transitions:

- **Spring-forward gap** — a wall-clock time that does not exist. :func:`materialize`
  returns ``None`` and the caller drops the candidate slot.
- **Fall-back overlap** — a wall-clock time that occurs twice. :func:`materialize`
  resolves to the *earlier* occurrence (``fold=0``), so each wall-clock label yields at
  most one slot. The offset-aware local rendering (:func:`to_local_iso`) still
  distinguishes the two occurrences by their offset.

Everything here is pure and stdlib-only (:mod:`zoneinfo`, PEP 495 ``fold``).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def materialize(day: date, hour: int, minute: int, tz: ZoneInfo) -> datetime | None:
    """Return the UTC instant for a teacher-local wall-clock time.

    Returns ``None`` when the wall-clock time does not exist on ``day`` in ``tz``
    (a spring-forward gap). Ambiguous fall-back times resolve to the earlier instant.
    """
    local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz, fold=0)
    utc = local.astimezone(UTC)
    # A nonexistent (gap) wall-clock time does not survive a round-trip through UTC:
    # zoneinfo maps it to a real instant whose local rendering differs from the input.
    round_tripped = utc.astimezone(tz)
    if (round_tripped.year, round_tripped.month, round_tripped.day) != (
        day.year,
        day.month,
        day.day,
    ) or (round_tripped.hour, round_tripped.minute) != (hour, minute):
        return None
    return utc


def normalize_to_utc(dt: datetime, tz: ZoneInfo) -> datetime:
    """Return the UTC instant for a booking timestamp.

    Offset-aware inputs are converted directly. Naive inputs are interpreted in the
    teacher's timezone ``tz`` (the same anchor as availability), resolving any fall-back
    ambiguity to the earlier occurrence (``fold=0``).
    """
    if dt.tzinfo is not None:
        return dt.astimezone(UTC)
    return dt.replace(tzinfo=tz, fold=0).astimezone(UTC)


def to_utc_iso(instant: datetime) -> str:
    """Render an instant as ISO-8601 UTC with a ``Z`` suffix."""
    return instant.astimezone(UTC).isoformat().replace("+00:00", "Z")


def to_local_iso(instant: datetime, tz: ZoneInfo) -> str:
    """Render an instant as offset-aware ISO-8601 in the teacher's timezone.

    The offset (e.g. ``+03:00`` vs ``+02:00``) disambiguates the fall-back hour.
    """
    return instant.astimezone(tz).isoformat()
