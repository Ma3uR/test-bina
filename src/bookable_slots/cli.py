"""Command-line adapter: JSON request in, slots JSON out.

Thin wrapper over :func:`bookable_slots.service.get_bookable_slots`. Exit codes:
``0`` success, ``2`` invalid input (unreadable, malformed JSON, or failed validation),
``1`` unexpected error.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from .service import get_bookable_slots

_EXIT_OK = 0
_EXIT_UNEXPECTED = 1
_EXIT_BAD_INPUT = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bookable-slots",
        description="Compute a teacher's free 30-minute bookable slots from a JSON request.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        help="path to a JSON request file (defaults to stdin)",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="path to write JSON output (defaults to stdout)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        raw = Path(args.input).read_text() if args.input else sys.stdin.read()
    except OSError as exc:
        print(f"error: cannot read input: {exc}", file=sys.stderr)
        return _EXIT_BAD_INPUT

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON: {exc}", file=sys.stderr)
        return _EXIT_BAD_INPUT

    try:
        slots = get_bookable_slots(payload)
    except ValidationError as exc:
        print(f"error: invalid request:\n{exc}", file=sys.stderr)
        return _EXIT_BAD_INPUT
    except Exception as exc:  # noqa: BLE001 - CLI boundary maps anything unexpected to exit 1
        print(f"error: {exc}", file=sys.stderr)
        return _EXIT_UNEXPECTED

    rendered = json.dumps([slot.model_dump() for slot in slots], indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n")
    else:
        print(rendered)
    return _EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
