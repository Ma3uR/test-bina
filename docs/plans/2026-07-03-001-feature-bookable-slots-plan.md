---
artifact_contract: ce-unified-plan/v1
artifact_readiness: implementation-ready
product_contract_source: ce-brainstorm
execution: code
type: feat
date: 2026-07-03
---

# Bookable Slots Service - Plan

**Product Contract preservation:** changed — Time model / Query range / Slot generation / Success criteria clarified (not rescoped) to resolve contradictions and undefined DST behavior surfaced in `ce-doc-review`; delivery shape changed from TypeScript to **Python** per user direction. Product scope (weekly rules, any-overlap, offset-aware bookings) unchanged.

---

## Goal Capsule

- **Objective:** Given a teacher's recurring weekly availability, their existing bookings, and a requested date range, return the free 30-minute slots a student could book — correct across timezones, DST transitions, and misaligned/partial bookings.
- **Product authority:** Product decisions settled in the Product Contract. Implementation shape (Python 3.12, Pydantic v2, `zoneinfo`, library + CLI) is the author's call per the brief, confirmed with the user.
- **Open blockers:** None. Overridable defaults (A1/A2) and the naive-input fallback are recorded in Open Questions.
- **Verification spine:** `pytest` suite green (incl. DST gap/fold cases), `mypy --strict` clean, `ruff` clean, CLI runs the corrected sample and returns the five expected slots.

---

## Product Contract

### Problem & outcome

Teachers publish recurring weekly availability. Students book 30-minute lessons into it. The service turns availability rules into concrete slots over a requested range, subtracts anything already booked, and returns the remaining bookable 30-minute slots. The brief's emphasis is **correctness on real-world inputs**, not just a working happy path.

### Primary actor

The booking system / student-facing flow that renders "here are the times you can book with this teacher."

### Time model (the correctness spine)

- **Recurring availability times are wall-clock local** (`"09:00"`), paired with the teacher's IANA timezone, and materialized to concrete UTC instants **per date**. The same wall-clock time maps to different UTC instants across a DST boundary (Europe/Chisinau: UTC+2 winter, UTC+3 summer).
- **Booking timestamps may be offset-aware or naive.** Offset-aware ISO-8601 (`...+03:00` or `Z`) is used directly; **naive** timestamps are interpreted in the teacher's IANA timezone (the same anchor as availability), so the brief's literal sample works. A booking's two ends must share the same awareness. *(Updated mid-execution: the brief's stated expected behavior for its naive sample took precedence over the earlier strict-rejection decision.)*
- **Query range dates are timezone-less calendar dates** (`"2026-06-01"`), resolved against the teacher's IANA timezone. They are **intentionally exempt** from the offset-aware rule — a calendar date has no offset. *(Resolves the requirements-vs-query-range contradiction found in review.)*
- **All conflict math happens in UTC-instant space.** Wall-clock is only a rule-authoring and presentation concern. A booking expressed in any offset compares correctly because both sides normalize to instants.

### Slot generation

- **A slot is a pair of UTC instants** with `slot.end = slot.start + 30 real minutes` (instant arithmetic). Wall-clock is used **only to enumerate candidate slot starts**; it never defines slot duration. *(Resolves the undefined-`slot.end` gap found in review — this is load-bearing for the overlap engine.)*
- **Candidate enumeration:** within a rule's wall-clock window `[start, end)`, step 30 wall-clock minutes producing candidate starts where the wall-clock `start + 30 min <= rule.end` (a full 30 minutes must fit before `end`; partial tail produces no slot). Each surviving candidate start is materialized to its UTC instant.
- **DST transition policy** (materializing a wall-clock time is not a total function during transitions):
  - **Spring-forward gap** (a wall time that does not exist, e.g. Chisinau 03:30 on 2026-03-29): the candidate is **dropped**. A day whose window overlaps the gap therefore yields *fewer* slots.
  - **Fall-back overlap** (a wall time that occurs twice, e.g. Chisinau 03:30 on 2026-10-25): emit the **first (earlier) occurrence only** (`fold=0`). One slot per wall-clock label — no duplicated-looking slots. *(Corrects the earlier "fall-back → more slots" claim, which was unreachable via wall-clock stepping.)*
  - Rationale: `zoneinfo` + PEP 495 `fold` express both cases natively; the offset-aware local output label (see Output) disambiguates fold for any consumer that needs it.
- **Multiple rules on the same weekday** are supported; identical generated slot instants are de-duplicated.

### Conflict / overlap semantics

- A slot is **unbookable if it overlaps a booking by any amount**, using half-open intervals: `booking.start < slot.end and booking.end > slot.start`. *(Default A2, overridable.)*
- Correct for bookings not aligned to 30-minute boundaries (a 09:15–09:45 booking blocks both the 09:00 and 09:30 slots).
- Zero-duration bookings (`start == end`) block nothing under the half-open rule.

### Query range semantics

- `query_range.from` / `to` are whole calendar dates; `to` is **inclusive**. *(Default A2, overridable.)*
- The range is expanded day-by-day; each date's weekday selects matching rules. Day membership is by calendar date in the teacher's timezone.

### Output representation

- Each slot returns **`start_utc` / `end_utc`** (ISO-8601 `Z`, authoritative) **and** **`start_local` / `end_local`** (offset-aware ISO-8601 in the teacher's timezone, for display). The offset in the local field disambiguates the fall-back hour naturally (`+03:00` vs `+02:00`).
- Output is sorted by `start_utc`, ascending, deterministic.

### Input validation (reject early, reject clearly)

- Booking with mixed awareness (one end naive, one offset-aware) → error. Unknown/invalid IANA timezone → error. Malformed `HH:MM` → error.
- Rule with `start >= end`, or a **midnight-crossing** rule (e.g. `22:00`–`02:00`), or `end == "24:00"` → **rejected** with a clear error. *(In-scope validation decision from review; splitting semantics for cross-midnight rules are out of scope.)*
- Booking with `start > end` → error.

### Scope

**In scope:** weekly day-of-week rules, multiple rules per day, DST-correct materialization with explicit gap/fold policy, offset-aware booking parsing + naive rejection, timezone-less query dates, single-day `start < end` rule validation, any-overlap conflict removal, dual UTC/local sorted output, edge-case test coverage, a JSON-in/JSON-out CLI.

**Out of scope (model kept extensible so these slot in without rework):** blackout/exception dates, one-off (non-recurring) availability, rule-level validity windows, midnight-crossing/multi-day rules, overlapping-rule merging beyond de-dup, inter-lesson buffers, per-student rules, pagination, an HTTP endpoint.

### Success criteria

1. **Happy path:** the corrected sample (offset-aware bookings) returns Monday 2026-06-01 slots `09:30, 10:00, 10:30, 11:00, 11:30` (09:00 removed as booked), each with correct `start_utc`/`start_local`.
2. **DST spring-forward:** a rule whose window spans the Chisinau gap on 2026-03-29 drops the nonexistent candidate(s) — assert the **exact** surviving start/end UTC instants, not just a count.
3. **DST fall-back:** a rule whose window spans the repeated hour on 2026-10-25 emits one slot per label (first occurrence) — assert the **exact** start/end UTC instants of the repeated-hour slot.
4. **Misaligned booking:** a 09:15–09:45 booking removes both the 09:00 and 09:30 slots.
5. **Naive fallback:** a naive booking timestamp is interpreted in the teacher's timezone and produces the same result as the equivalent offset-aware booking; the brief's original naive sample returns the five expected slots.
6. **Query-date handling:** timezone-less `from`/`to` are accepted (not rejected as naive) and bound days in the teacher's timezone.
7. **Rule validation:** `start>=end` and midnight-crossing rules are rejected with clear errors.
8. **Determinism:** output is sorted by `start_utc` and stable across runs.

### Assumptions (flagged, overridable)

- **A1:** Weekly-recurring-only rule scope (richer exception model deferred).
- **A2:** Any-overlap-blocks + `to`-inclusive boundary semantics.
- **A3 (resolved):** The brief's literal naive sample is accepted — naive booking times are interpreted in the teacher's timezone. Both `examples/sample.json` (naive) and `examples/sample_corrected.json` (offset-aware) return the same five slots.

---

## Planning Contract

### Delivery shape

- **Language/runtime:** Python 3.12 (`zoneinfo` stdlib, modern typing).
- **Dependencies:** Pydantic v2 (parsing + validation; `AwareDatetime` enforces the naive-rejection rule declaratively). CLI uses stdlib `argparse` — no extra dep. Dev: `pytest`, `ruff`, `mypy`.
- **Packaging:** `pyproject.toml`, src-layout, installable (`pip install -e .`), console entry point `bookable-slots`.
- **Boundary:** pure `get_bookable_slots(request) -> list[Slot]` core with no I/O; the CLI is a thin adapter (read JSON → validate → call core → print JSON).

### Key Technical Decisions

- **KTD1 — Pydantic v2 for the I/O boundary; core stays pure.** Request/response are Pydantic models; `AwareDatetime` on `Booking` fields rejects naive input at parse time with field-named errors (Success criterion 5) for free. The scheduling core receives already-validated, typed data and returns plain dataclasses/models — no validation logic leaks into the algorithm.
- **KTD2 — `zoneinfo` + PEP 495 `fold` is the DST engine.** Wall-clock→instant materialization uses `datetime(..., tzinfo=ZoneInfo(tz))`; gap detection via round-trip mismatch (`dt != dt.astimezone(utc).astimezone(tz)`); fall-back handled by emitting `fold=0`. No third-party tz library.
- **KTD3 — Slots are instant pairs; wall-clock only enumerates starts.** `end = start + timedelta(minutes=30)`. The overlap predicate operates purely on instants, making conflict math well-defined across DST boundaries (see adversarial review).
- **KTD4 — Fail-fast validation of rule geometry.** `start < end`, single-day, well-formed `HH:MM` enforced in the model layer; midnight-crossing rejected rather than silently mis-materialized.
- **KTD5 — Dual output, UTC authoritative.** `start_utc` is truth; `start_local` is an offset-aware convenience whose offset disambiguates fall-back. Avoids the ambiguity of a bare local wall-clock string.

### High-Level Technical Design

Data flow (CLI path shown; library callers enter at `get_bookable_slots`):

```mermaid
flowchart TD
    A[JSON input] -->|argparse reads stdin/file| B[Pydantic parse + validate]
    B -->|naive datetime / bad tz / bad rule| E[ValidationError -> exit 2]
    B -->|BookableSlotsRequest| C[expand availability]
    C -->|iterate dates in range,<br/>match weekday| D[materialize candidates<br/>wall-clock -> UTC instant<br/>drop gap / fold=0]
    D -->|candidate Slot instants,<br/>de-duplicated| F[remove conflicts<br/>half-open overlap vs bookings]
    F -->|free slots| G[sort by start_utc,<br/>build UTC+local output]
    G --> H[JSON output / list_of_Slot]
```

Module boundaries:

```mermaid
flowchart LR
    cli[cli.py] --> service[service.py<br/>get_bookable_slots]
    service --> models[models.py<br/>Pydantic I/O]
    service --> availability[availability.py<br/>rule expansion]
    availability --> tz[timezone.py<br/>materialize + DST policy]
    models --> errors[errors.py]
    cli --> errors
```

### Output Structure

```
pyproject.toml
README.md
src/bookable_slots/
    __init__.py          # public API: get_bookable_slots, models, errors
    models.py            # Pydantic v2: AvailabilityRule, Booking, QueryRange, BookableSlotsRequest, Slot
    errors.py            # SchedulingError hierarchy (validation surfaced via Pydantic)
    timezone.py          # wall-clock <-> UTC instant, gap detection, fold policy
    availability.py      # expand rules over date range -> candidate Slot instants
    service.py           # get_bookable_slots: expand -> subtract bookings -> sort -> output
    cli.py               # argparse adapter: JSON in -> slots out
tests/
    test_models.py       # validation: naive rejection, bad tz, rule geometry
    test_timezone.py     # materialization + gap/fold unit cases
    test_availability.py # rule expansion, fits-before-end, multi-rule de-dup
    test_service.py      # end-to-end incl. sample scenario, overlap removal
    test_dst.py          # spring-forward drop, fall-back first-occurrence
    test_cli.py          # JSON round-trip, exit codes
examples/
    sample.json          # brief's original (naive) input — documents the rejection
    sample_corrected.json# offset-aware version that returns the 5 expected slots
```

---

## Implementation Units

### U1. Project scaffolding and tooling

- **Goal:** Installable src-layout package with pinned tooling so every later unit lands against a working test/lint/type harness.
- **Requirements:** Delivery shape (Planning Contract).
- **Dependencies:** none.
- **Files:** `pyproject.toml`, `src/bookable_slots/__init__.py`, `README.md`, `tests/__init__.py` (if needed).
- **Approach:** `pyproject.toml` with build backend, `project.dependencies = ["pydantic>=2"]`, `optional-dependencies.dev = ["pytest", "ruff", "mypy"]`, console script `bookable-slots = "bookable_slots.cli:main"`, `[tool.mypy] strict = true`, `[tool.ruff]` sensible defaults. Python `requires-python = ">=3.12"`.
- **Patterns to follow:** standard PEP 621 src-layout.
- **Test expectation:** none — scaffolding only. Verified by `pip install -e ".[dev]"` succeeding and `pytest` collecting zero tests without error.
- **Verification:** editable install works; `ruff check` and `mypy src` run (clean on empty package).

### U2. Domain models and validation

- **Goal:** Pydantic v2 models that parse the request and enforce every input rule at the boundary.
- **Requirements:** Input validation; Success criteria 5, 6, 7.
- **Dependencies:** U1.
- **Files:** `src/bookable_slots/models.py`, `src/bookable_slots/errors.py`, `tests/test_models.py`.
- **Approach:** `Booking` uses `AwareDatetime` for `start`/`end` (naive → error automatically) with a validator asserting `start <= end`. `AvailabilityRule` has `rule: Literal["weekly"]`, `day_of_week: DayOfWeek` (enum), `start`/`end` parsed from `HH:MM` with a validator enforcing well-formedness, `start < end`, single-day, and rejecting `24:00`. `QueryRange` uses `date` (not datetime) for `from`/`to` so bare calendar dates are accepted and offset-aware strings for these are not required; validator asserts `from <= to`. `BookableSlotsRequest` validates `timezone` against `zoneinfo.available_timezones()` (or by attempting `ZoneInfo(tz)`), raising a clear error. `Slot` is the output model (`start_utc`, `end_utc`, `start_local`, `end_local`). `errors.py` defines a small `SchedulingError` base for any non-Pydantic domain errors.
- **Patterns to follow:** Pydantic v2 field validators / `Annotated` types.
- **Test scenarios:**
  - Covers AE5. Naive booking datetime (`2026-06-01T09:00:00`) → `ValidationError` naming the field.
  - Offset-aware booking (`...+03:00`, and `...Z`) → parses to aware datetime.
  - Covers AE7. Rule `start >= end` (`12:00`–`09:00`, `10:00`–`10:00`) → error.
  - Covers AE7. Midnight-crossing rule (`22:00`–`02:00`) and `end == "24:00"` → error.
  - Malformed `HH:MM` (`9:00`, `25:00`, `09:60`) → error.
  - Unknown timezone (`Europe/Nowhere`) → error; valid IANA (`Europe/Chisinau`) → ok.
  - Covers AE6. `QueryRange` with bare dates (`2026-06-01`) → accepted; `from > to` → error.
  - Unknown `day_of_week` → error.

### U3. Timezone materialization and DST policy

- **Goal:** The correctness spine — convert a wall-clock local time to a UTC instant, DST-correctly, with explicit gap/fold handling.
- **Requirements:** Time model; Slot generation; Success criteria 2, 3.
- **Dependencies:** U1.
- **Files:** `src/bookable_slots/timezone.py`, `tests/test_timezone.py`.
- **Approach:** `materialize(d: date, hh: int, mm: int, tz: ZoneInfo) -> datetime | None` builds `datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)` and returns its UTC-normalized instant. Gap detection: round-trip the aware datetime through UTC and back; if the wall-clock components change, the time is nonexistent → return `None` (caller drops it). Fall-back: construct with `fold=0` so the earlier instant is chosen. Provide `to_local_iso(instant: datetime, tz: ZoneInfo) -> str` returning offset-aware ISO in the teacher zone. Keep this module pure and dependency-free beyond stdlib.
- **Technical design (directional):** gap check ≈ `aware.astimezone(utc).astimezone(tz).replace(tzinfo=None) != datetime(d,hh,mm)`.
- **Patterns to follow:** PEP 495 `fold`; `zoneinfo.ZoneInfo`.
- **Test scenarios:**
  - Winter wall 09:00 Chisinau → `07:00Z` (UTC+2); summer wall 09:00 → `06:00Z` (UTC+3).
  - Covers AE2. Spring-forward gap (2026-03-29): a wall time inside the gap → `None`.
  - Covers AE3. Fall-back (2026-10-25): the repeated wall time materializes to the earlier instant (fold=0); assert the exact UTC instant.
  - `to_local_iso` renders the correct offset on both sides of a transition (`+03:00` vs `+02:00`).
  - Non-transition day: 30-min-apart wall times → 30-min-apart instants.

### U4. Availability expansion

- **Goal:** Expand weekly rules across the query range into candidate slot instants.
- **Requirements:** Slot generation; Query range semantics; Success criterion 1.
- **Dependencies:** U2, U3.
- **Files:** `src/bookable_slots/availability.py`, `tests/test_availability.py`.
- **Approach:** Iterate each calendar date from `from` to `to` inclusive. Map date → weekday; select matching rules. For each rule, enumerate wall-clock candidate starts stepping 30 minutes while `start + 30min <= rule.end` (wall-clock). Materialize each start (U3); drop `None` (gap). Build candidate `(start_instant, start_instant + 30min)` pairs. De-duplicate identical start instants across multiple rules. Return candidates (unsorted ok; service sorts).
- **Patterns to follow:** pure function returning value objects; no I/O.
- **Test scenarios:**
  - Covers AE1. Rule Mon 09:00–12:00 over 2026-06-01..07 → six candidate starts on Monday only (09:00…11:30), correct instants.
  - Rule 09:00–09:20 → zero slots (no full 30 min fits).
  - Rule 09:00–10:00 → exactly 09:00 and 09:30.
  - Two overlapping rules same day (09:00–11:00 and 10:00–12:00) → de-duplicated union, no repeated instants.
  - Weekday with no matching rule → zero candidates.
  - Range where `from`/`to` exclude the ruled weekday → zero candidates; inclusive `to` includes the final day.

### U5. Conflict removal and service assembly

- **Goal:** The public `get_bookable_slots` — subtract bookings, sort, produce dual-representation output.
- **Requirements:** Conflict/overlap semantics; Output representation; Success criteria 1, 4, 8.
- **Dependencies:** U2, U3, U4.
- **Files:** `src/bookable_slots/service.py`, `src/bookable_slots/__init__.py` (export), `tests/test_service.py`.
- **Approach:** `get_bookable_slots(request: BookableSlotsRequest) -> list[Slot]`: expand candidates (U4); remove any candidate overlapping any booking via half-open predicate `b.start < slot.end and b.end > slot.start`; sort by `start_utc`; map to `Slot` output with UTC + offset-aware local (U3). Accepts either a validated model or raw dict (parse via model). Export from `__init__`.
- **Patterns to follow:** thin orchestration over U3/U4 primitives.
- **Test scenarios:**
  - Covers AE1. Corrected sample scenario → exactly `09:30,10:00,10:30,11:00,11:30` with correct UTC + local.
  - Covers AE4. Misaligned booking 09:15–09:45 → removes 09:00 and 09:30.
  - Booking exactly matching a slot (09:00–09:30) → removes only that slot.
  - Booking spanning multiple slots (09:00–10:30) → removes 09:00, 09:30, 10:00.
  - Zero-duration booking (09:00–09:00) → removes nothing.
  - Booking outside availability → no effect.
  - Covers AE8. Output sorted by `start_utc`; multi-rule input yields globally sorted, de-duplicated slots.
  - Empty availability or empty range → empty list.

### U6. CLI adapter

- **Goal:** `bookable-slots` command: JSON in → slots JSON out, with correct exit codes.
- **Requirements:** Delivery shape (CLI surface).
- **Dependencies:** U5.
- **Files:** `src/bookable_slots/cli.py`, `tests/test_cli.py`.
- **Approach:** `argparse` with optional positional input file (default stdin) and `--output` (default stdout). Read JSON, construct `BookableSlotsRequest`, call `get_bookable_slots`, dump `[Slot, ...]` as JSON. Exit 0 on success, exit 2 on validation error (print field-level message to stderr), exit 1 on unexpected error. `main()` is the console entry point.
- **Execution note:** thin adapter — prefer a couple of end-to-end CLI tests over deep unit coverage.
- **Test scenarios:**
  - Corrected sample via stdin → exit 0, prints the five expected slots as JSON.
  - Original naive sample → exit 2, stderr names the naive field.
  - Malformed JSON → exit 2 with a clear message.
  - `--output` writes to a file.

### U7. Examples and README

- **Goal:** Runnable examples (including the corrected sample) and usage docs.
- **Requirements:** A3; developer onboarding.
- **Dependencies:** U6.
- **Files:** `examples/sample.json`, `examples/sample_corrected.json`, `README.md`.
- **Approach:** `sample.json` is the brief's original naive input (documents the rejection). `sample_corrected.json` uses `...+03:00` bookings and returns the five expected slots. README covers install, library usage (`get_bookable_slots`), CLI usage, the time-model contract (offset-aware bookings vs. calendar query dates), and the DST policy.
- **Test expectation:** none — docs/data. Verified by U6's CLI test consuming `sample_corrected.json` and by a doctest-style check that `sample.json` is rejected.

---

## Verification Contract

- `pip install -e ".[dev]"` succeeds on Python 3.12.
- `pytest` green, including `test_dst.py` (spring-forward drop + fall-back first-occurrence with exact instant assertions) and the sample scenario.
- `mypy src` clean under `strict`.
- `ruff check` clean.
- `bookable-slots examples/sample_corrected.json` prints the five expected slots; `bookable-slots examples/sample.json` exits 2 naming the naive field.

## Definition of Done

- All U1–U7 landed; every feature-bearing unit's test scenarios implemented and passing.
- All eight Success criteria demonstrably met (each maps to at least one test).
- Product Contract preserved except the clarifications noted at the top; no product scope silently changed.
- README documents the time-model contract and DST policy.

---

## Open Questions

- **Naive-input fallback (RESOLVED):** naive booking timestamps are interpreted in the teacher's IANA timezone rather than rejected, so the brief's stated expected behavior for its naive sample holds. Offset-aware bookings are still supported and preferred for cross-timezone callers.
- **A2 boundary defaults:** confirm `to`-inclusive (vs exclusive) and any-overlap (vs. buffer-aware) before production; both are single-line changes but shift results.
- **Fall-back second occurrence:** we emit only the earlier occurrence of a repeated hour. If a teacher genuinely wants both real hours bookable, revisit — offset-aware local labels already disambiguate them.
