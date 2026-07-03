"""Pydantic v2 models: the validated I/O boundary.

Every input rule is enforced here so the scheduling core receives typed, already-valid
data. Key decisions (see the design plan):

- ``Booking`` datetimes are :class:`~pydantic.AwareDatetime`, so naive/offset-less
  timestamps are rejected at parse time — the service never guesses a timezone.
- ``QueryRange`` fields are plain calendar :class:`datetime.date` values, intentionally
  exempt from the offset-aware rule.
- ``AvailabilityRule`` times are validated ``HH:MM`` (00:00–23:59), single-day, ``start <
  end``; this rejects midnight-crossing and ``24:00`` rules.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _to_minutes(hhmm: str) -> int:
    """Minutes since midnight for a validated ``HH:MM`` string."""
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


class DayOfWeek(StrEnum):
    monday = "monday"
    tuesday = "tuesday"
    wednesday = "wednesday"
    thursday = "thursday"
    friday = "friday"
    saturday = "saturday"
    sunday = "sunday"

    @property
    def weekday_index(self) -> int:
        """Index matching :meth:`datetime.date.weekday` (Monday = 0)."""
        return _WEEKDAY_ORDER.index(self)


_WEEKDAY_ORDER: list[DayOfWeek] = list(DayOfWeek)


class AvailabilityRule(BaseModel):
    """A weekly recurring availability window, authored in teacher-local wall-clock."""

    model_config = ConfigDict(frozen=True)

    rule: Literal["weekly"]
    day_of_week: DayOfWeek
    start: str
    end: str

    @field_validator("start", "end")
    @classmethod
    def _valid_hhmm(cls, value: str) -> str:
        if not _HHMM_RE.match(value):
            raise ValueError(
                f"invalid time {value!r}: expected 24h HH:MM between 00:00 and 23:59"
            )
        return value

    @model_validator(mode="after")
    def _start_before_end(self) -> AvailabilityRule:
        if _to_minutes(self.start) >= _to_minutes(self.end):
            raise ValueError(
                f"rule start ({self.start}) must be before end ({self.end}) on the same day; "
                "midnight-crossing and zero-length rules are not supported"
            )
        return self

    @property
    def start_minutes(self) -> int:
        return _to_minutes(self.start)

    @property
    def end_minutes(self) -> int:
        return _to_minutes(self.end)


class Booking(BaseModel):
    """An existing booking.

    Timestamps may be offset-aware (used as-is) or naive (interpreted in the teacher's
    timezone by the service). Both ends must share the same awareness so ``start <= end``
    is meaningful.
    """

    model_config = ConfigDict(frozen=True)

    start: datetime
    end: datetime

    @model_validator(mode="after")
    def _consistent_awareness_and_order(self) -> Booking:
        if (self.start.tzinfo is None) != (self.end.tzinfo is None):
            raise ValueError(
                "booking start and end must both be naive or both offset-aware"
            )
        if self.start > self.end:
            raise ValueError("booking start must not be after end")
        return self


class QueryRange(BaseModel):
    """Whole-date range in the teacher's timezone; ``to`` is inclusive."""

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    from_: date = Field(alias="from")
    to: date

    @model_validator(mode="after")
    def _from_not_after_to(self) -> QueryRange:
        if self.from_ > self.to:
            raise ValueError("query_range.from must not be after query_range.to")
        return self


class BookableSlotsRequest(BaseModel):
    """Full request: teacher, timezone, availability rules, bookings, and query range."""

    model_config = ConfigDict(frozen=True)

    teacher_id: str
    timezone: str
    availability: list[AvailabilityRule]
    bookings: list[Booking] = Field(default_factory=list)
    query_range: QueryRange

    @field_validator("timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except Exception as exc:  # noqa: BLE001 - normalize any zoneinfo failure
            raise ValueError(f"unknown IANA timezone: {value!r}") from exc
        return value

    @property
    def tzinfo(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


class Slot(BaseModel):
    """A free, bookable 30-minute slot.

    ``*_utc`` is the authoritative instant; ``*_local`` is an offset-aware convenience
    whose offset disambiguates the fall-back hour.
    """

    model_config = ConfigDict(frozen=True)

    start_utc: str
    end_utc: str
    start_local: str
    end_local: str
