"""Unit tests for ical-conflict-find."""

from __future__ import annotations

import json

import pytest

from src.ical_conflict_find import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_calendar_conflicts,
    export_ics_invite,
    find_meeting_slots,
    handle_tool_call,
    main,
    parse_ics_events,
)


def _sample_calendars() -> dict[str, list[dict[str, str]]]:
    return {
        "alice": [
            {"title": "Standup", "start": "2026-06-25T09:00:00Z", "end": "2026-06-25T09:30:00Z"},
            {"title": "Design Review", "start": "2026-06-25T09:30:00Z", "end": "2026-06-25T10:30:00Z"},
            {"title": "Sync", "start": "2026-06-25T10:35:00Z", "end": "2026-06-25T11:00:00Z"},
        ],
        "bob": [
            {"title": "Sprint Plan", "start": "2026-06-25T09:15:00Z", "end": "2026-06-25T10:15:00Z"},
            {"title": "1:1", "start": "2026-06-25T10:00:00Z", "end": "2026-06-25T10:30:00Z"},
        ],
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ical-conflict-find"
    assert [t["name"] for t in TOOL_SPEC] == [
        "detect_calendar_conflicts",
        "find_meeting_slots",
        "parse_ics_events",
        "export_ics_invite",
    ]


def test_detect_conflicts_overlaps_and_fatigue() -> None:
    res = detect_calendar_conflicts(_sample_calendars(), min_buffer_minutes=10, fatigue_streak_count=3)
    assert res["total_overlaps"] == 1
    assert res["overlaps"][0]["member"] == "bob"
    assert res["overlaps"][0]["overlap_minutes"] == 15.0
    assert res["total_fatigue_streaks"] == 1
    assert res["fatigue_alerts"][0]["member"] == "alice"
    assert res["fatigue_alerts"][0]["meeting_count"] == 3


def test_find_meeting_slots_ranks_by_fairness() -> None:
    res = find_meeting_slots(
        calendars={
            "alice": [{"title": "Busy", "start": "2026-06-25T09:00:00Z", "end": "2026-06-25T10:00:00Z"}],
            "bob": [{"title": "Busy", "start": "2026-06-25T11:00:00Z", "end": "2026-06-25T12:00:00Z"}],
        },
        day_start="2026-06-25T08:00:00Z",
        day_end="2026-06-25T16:00:00Z",
        duration_minutes=45,
        buffer_minutes=5,
        member_tz_offsets={"alice": 0.0, "bob": 2.0},
        work_hours=[9, 18],
        max_results=3,
    )
    assert res["total_candidate_slots"] > 0
    best = res["recommended_slots"][0]
    assert best["fairness_score"] == 100.0
    assert "alice" in best["local_times"]
    assert "bob" in best["local_times"]


def test_find_meeting_slots_invalid_window() -> None:
    with pytest.raises(ValueError, match="day_end"):
        find_meeting_slots(
            calendars=_sample_calendars(),
            day_start="2026-06-25T18:00:00Z",
            day_end="2026-06-25T08:00:00Z",
        )


def test_export_and_parse_ics_roundtrip() -> None:
    inv = export_ics_invite(
        summary="Architecture Sync",
        start="2026-06-25T14:00:00Z",
        end="2026-06-25T14:45:00Z",
        description="Review Q3 roadmap",
        attendees=["alice@example.test", "bob@example.test"],
    )
    assert "BEGIN:VCALENDAR" in inv["ics"]
    assert "UID:" in inv["ics"]
    parsed = parse_ics_events(inv["ics"])
    assert parsed["event_count"] == 1
    ev = parsed["events"][0]
    assert ev["summary"] == "Architecture Sync"
    assert ev["start"] == "2026-06-25T14:00:00Z"
    assert ev["end"] == "2026-06-25T14:45:00Z"
    assert ev["attendees"] == ["alice@example.test", "bob@example.test"]


def test_export_ics_rejects_bad_times() -> None:
    with pytest.raises(ValueError, match="after start"):
        export_ics_invite("Bad", "2026-06-25T14:00:00Z", "2026-06-25T13:00:00Z")


def test_parse_ics_rejects_empty() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        parse_ics_events("")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("detect_calendar_conflicts", {"calendars": _sample_calendars()})
    assert out["ok"] is True
    assert out["result"]["member_count"] == 2

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
