# bookable-slots

Given a teacher's **recurring weekly availability**, their **existing bookings**, and a
**requested date range**, return the free **30-minute slots** a student could book — correct
across timezones, DST transitions, and misaligned/partial bookings.

> Full design and rationale: [`docs/plans/2026-07-03-001-feature-bookable-slots-plan.md`](docs/plans/2026-07-03-001-feature-bookable-slots-plan.md)

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Requires Python 3.12+.

## Library usage

```python
from bookable_slots import get_bookable_slots

slots = get_bookable_slots({
    "teacher_id": "t_001",
    "timezone": "Europe/Chisinau",
    "availability": [
        {"rule": "weekly", "day_of_week": "monday", "start": "09:00", "end": "12:00"}
    ],
    "bookings": [
        {"start": "2026-06-01T09:00:00+03:00", "end": "2026-06-01T09:30:00+03:00"}
    ],
    "query_range": {"from": "2026-06-01", "to": "2026-06-07"},
})

for s in slots:
    print(s.start_local, "→", s.end_local, f"({s.start_utc})")
```

## CLI usage

```bash
# JSON in (stdin or file) → slots JSON out
bookable-slots examples/sample_corrected.json
cat examples/sample_corrected.json | bookable-slots
```

Exit codes: `0` success, `2` invalid input (message names the offending field), `1` unexpected error.

Two example requests ship in [`examples/`](examples/):

- `sample.json` — the brief's original input, with **naive** booking timestamps.
- `sample_corrected.json` — the same request with **offset-aware** bookings.

Both return the same five slots: naive booking times are interpreted in the teacher's
timezone, offset-aware ones are used directly.

## The time-model contract

This is the part that makes the service correct on real-world inputs:

- **Availability times are wall-clock local** (`"09:00"`) in the teacher's IANA timezone, and
  are materialized to concrete UTC instants **per date** — so `09:00` in Chisinau is a different
  UTC instant in summer (UTC+3) than in winter (UTC+2).
- **Bookings** may be offset-aware ISO-8601 (`...+03:00` or `Z`), used directly, or
  **naive** (`2026-06-01T09:00:00`), interpreted in the teacher's timezone — the same
  anchor as availability. A booking's two ends must share the same awareness.
- **Query dates** (`from`/`to`) are plain calendar dates, resolved in the teacher's timezone.
  `to` is **inclusive**.
- All conflict math happens in **UTC-instant space**.

### DST policy

- **Spring-forward** (a wall-clock time that does not exist): that candidate slot is dropped.
- **Fall-back** (a wall-clock time that occurs twice): only the first occurrence is offered. The
  `start_local`/`end_local` output carries the correct offset, so the two occurrences are
  distinguishable if you need them.

See the design plan for the full list of decisions and what is intentionally out of scope
(blackout dates, one-off availability, inter-lesson buffers, an HTTP endpoint, …).
