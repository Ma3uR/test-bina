"""Compute a teacher's bookable 30-minute lesson slots.

Public API::

    from bookable_slots import get_bookable_slots
"""

from .errors import SchedulingError
from .models import (
    AvailabilityRule,
    BookableSlotsRequest,
    Booking,
    DayOfWeek,
    QueryRange,
    Slot,
)
from .service import get_bookable_slots

__version__ = "0.1.0"

__all__ = [
    "AvailabilityRule",
    "Booking",
    "BookableSlotsRequest",
    "DayOfWeek",
    "QueryRange",
    "SchedulingError",
    "Slot",
    "get_bookable_slots",
]
