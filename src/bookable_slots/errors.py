"""Domain error hierarchy.

Input validation is enforced by the Pydantic models in :mod:`bookable_slots.models`,
which raise :class:`pydantic.ValidationError`. ``SchedulingError`` is the base for any
non-validation domain error the core or adapters need to raise.
"""

from __future__ import annotations


class SchedulingError(Exception):
    """Base class for all bookable-slots domain errors."""
