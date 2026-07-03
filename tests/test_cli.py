"""Tests for the CLI adapter (U6)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bookable_slots.cli import main

_VALID_REQUEST = {
    "teacher_id": "t_001",
    "timezone": "Europe/Chisinau",
    "availability": [{"rule": "weekly", "day_of_week": "monday", "start": "09:00", "end": "12:00"}],
    "bookings": [{"start": "2026-06-01T09:00:00+03:00", "end": "2026-06-01T09:30:00+03:00"}],
    "query_range": {"from": "2026-06-01", "to": "2026-06-07"},
}


def _write(tmp_path: Path, payload: object) -> str:
    path = tmp_path / "request.json"
    path.write_text(json.dumps(payload))
    return str(path)


def test_valid_file_returns_zero_and_prints_five_slots(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main([_write(tmp_path, _VALID_REQUEST)])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert [s["start_local"] for s in out] == [
        "2026-06-01T09:30:00+03:00",
        "2026-06-01T10:00:00+03:00",
        "2026-06-01T10:30:00+03:00",
        "2026-06-01T11:00:00+03:00",
        "2026-06-01T11:30:00+03:00",
    ]


def test_stdin_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(_VALID_REQUEST)))
    assert main([]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 5


def test_naive_booking_succeeds_interpreted_in_teacher_tz(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = {
        **_VALID_REQUEST,
        "bookings": [{"start": "2026-06-01T09:00:00", "end": "2026-06-01T09:30:00"}],
    }
    code = main([_write(tmp_path, payload)])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert [s["start_local"] for s in out] == [
        "2026-06-01T09:30:00+03:00",
        "2026-06-01T10:00:00+03:00",
        "2026-06-01T10:30:00+03:00",
        "2026-06-01T11:00:00+03:00",
        "2026-06-01T11:30:00+03:00",
    ]


def test_invalid_request_returns_exit_2_and_names_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = {**_VALID_REQUEST, "timezone": "Europe/Nowhere"}
    code = main([_write(tmp_path, payload)])
    assert code == 2
    err = capsys.readouterr().err
    assert "invalid request" in err
    assert "timezone" in err


def test_malformed_json_returns_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    code = main([str(path)])
    assert code == 2
    assert "invalid JSON" in capsys.readouterr().err


def test_output_flag_writes_to_file(tmp_path: Path) -> None:
    out_path = tmp_path / "out.json"
    code = main([_write(tmp_path, _VALID_REQUEST), "--output", str(out_path)])
    assert code == 0
    assert len(json.loads(out_path.read_text())) == 5


def test_unreadable_input_returns_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main([str(tmp_path / "does_not_exist.json")])
    assert code == 2
    assert "cannot read input" in capsys.readouterr().err
