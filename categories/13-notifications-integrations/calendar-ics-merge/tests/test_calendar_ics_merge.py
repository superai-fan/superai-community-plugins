"""Unit tests for calendar-ics-merge."""

from __future__ import annotations

import json

import pytest

from src.calendar_ics_merge import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_merged_overlaps,
    expand_simple_recurrences,
    handle_tool_call,
    main,
    merge_ics_feeds,
    parse_ics_feed,
)

FEED_A = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:ev-1@example.test
SEQUENCE:1
DTSTAMP:20260628T080000Z
DTSTART:20260629T090000Z
DTEND:20260629T100000Z
SUMMARY:Weekly Sync
RRULE:FREQ=WEEKLY;COUNT=3
END:VEVENT
BEGIN:VEVENT
UID:ev-2@example.test
DTSTART;TZID=Asia/Shanghai:20260629T173000
DTEND;TZID=Asia/Shanghai:20260629T183000
SUMMARY:Release Readiness
END:VEVENT
END:VCALENDAR
"""

FEED_B = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:ev-1@example.test
SEQUENCE:2
DTSTAMP:20260628T100000Z
DTSTART:20260629T090000Z
DTEND:20260629T100000Z
SUMMARY:Weekly Sync (Updated)
END:VEVENT
END:VCALENDAR
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-calendar-ics-merge"
    assert [t["name"] for t in TOOL_SPEC] == [
        "parse_ics_feed",
        "merge_ics_feeds",
        "detect_merged_overlaps",
        "expand_simple_recurrences",
    ]


def test_parse_ics_feed_normalizes_tzid_to_utc() -> None:
    parsed = parse_ics_feed(FEED_A, source_name="team-a")
    assert parsed["event_count"] == 2
    ev2 = next(e for e in parsed["events"] if e["uid"] == "ev-2@example.test")
    assert ev2["start"] == "2026-06-29T09:30:00Z"
    assert ev2["end"] == "2026-06-29T10:30:00Z"


def test_merge_ics_feeds_dedups_by_uid_and_keeps_newer_sequence() -> None:
    merged = merge_ics_feeds(
        feeds=[{"name": "a", "ics_text": FEED_A}, {"name": "b", "ics_text": FEED_B}],
        calendar_name="Unified",
    )
    assert merged["input_event_count"] == 3
    assert merged["merged_event_count"] == 2
    assert merged["duplicates_removed"] == 1
    ev1 = next(e for e in merged["events"] if e["uid"] == "ev-1@example.test")
    assert ev1["summary"] == "Weekly Sync (Updated)"
    assert ev1["sequence"] == 2
    assert "X-WR-CALNAME:Unified" in merged["merged_ics"]


def test_detect_merged_overlaps_finds_conflict() -> None:
    merged = merge_ics_feeds([{"name": "a", "ics_text": FEED_A}])
    ov = detect_merged_overlaps(merged["events"])
    assert ov["overlap_count"] == 1
    assert ov["overlaps"][0]["overlap_minutes"] == 30.0


def test_expand_simple_recurrences_weekly_count() -> None:
    parsed = parse_ics_feed(FEED_A)
    exp = expand_simple_recurrences(parsed["events"], window_end="2026-07-31T00:00:00Z")
    sync_instances = [e for e in exp["events"] if e["uid"] == "ev-1@example.test"]
    assert len(sync_instances) == 3
    assert sync_instances[1]["start"] == "2026-07-06T09:00:00Z"
    assert sync_instances[2]["start"] == "2026-07-13T09:00:00Z"


def test_detect_overlaps_rejects_bad_duration() -> None:
    with pytest.raises(ValueError, match="after start"):
        detect_merged_overlaps([{"start": "2026-06-29T10:00:00Z", "end": "2026-06-29T09:00:00Z"}])


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="between 1 and 100"):
        expand_simple_recurrences([], window_end="2026-07-01T00:00:00Z", max_instances_per_event=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("parse_ics_feed", {"ics_text": FEED_B})
    assert out["ok"] is True
    assert out["result"]["event_count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
