"""Unit tests for superai-ics-rrule-expand."""

from __future__ import annotations

import pytest

from src.ics_rrule_expand import (
    PLUGIN_ID,
    TOOL_SPEC,
    describe_rrule_bilingual,
    detect_series_conflicts,
    expand_rrule,
    handle_tool_call,
    main,
    parse_rrule,
)


def test_parse_rrule_valid_and_prefix():
    parsed = parse_rrule("RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,FR;COUNT=4")
    assert parsed["freq"] == "WEEKLY"
    assert parsed["interval"] == 2
    assert parsed["byday"] == ["MO", "FR"]
    assert parsed["count"] == 4


def test_parse_rrule_rejects_count_and_until():
    with pytest.raises(ValueError):
        parse_rrule("FREQ=DAILY;COUNT=3;UNTIL=20261010T000000Z")


def test_expand_weekly_byday_with_exdate():
    res = expand_rrule(
        dtstart="2026-10-05T09:00:00Z",
        rrule="FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=5",
        exdates=["2026-10-07T09:00:00Z"],
    )
    assert res["skipped_exdates"] == 1
    assert res["occurrence_count"] == 4
    assert "2026-10-07T09:00:00Z" not in res["occurrences"]
    assert res["occurrences"][0] == "2026-10-05T09:00:00Z"


def test_expand_monthly_skips_short_month_day_31():
    res = expand_rrule(
        dtstart="2026-01-31T10:00:00Z",
        rrule="FREQ=MONTHLY;BYMONTHDAY=31;COUNT=3",
    )
    assert res["occurrences"] == [
        "2026-01-31T10:00:00Z",
        "2026-03-31T10:00:00Z",
        "2026-05-31T10:00:00Z",
    ]


def test_expand_daily_with_until_and_window():
    res = expand_rrule(
        dtstart="2026-10-01T08:00:00Z",
        rrule="FREQ=DAILY;INTERVAL=2;UNTIL=20261010T080000Z",
        window_start="2026-10-03T00:00:00Z",
        window_end="2026-10-08T00:00:00Z",
    )
    assert res["occurrences"] == [
        "2026-10-03T08:00:00Z",
        "2026-10-05T08:00:00Z",
        "2026-10-07T08:00:00Z",
    ]


def test_detect_series_conflicts_finds_overlap():
    conflicts = detect_series_conflicts(
        series_list=[
            {"id": "standup", "dtstart": "2026-10-05T09:00:00Z", "rrule": "FREQ=DAILY", "duration_minutes": 30},
            {"id": "triage", "dtstart": "2026-10-05T09:15:00Z", "rrule": "FREQ=WEEKLY;BYDAY=MO", "duration_minutes": 45},
        ],
        window_start="2026-10-05T00:00:00Z",
        window_end="2026-10-07T00:00:00Z",
    )
    assert conflicts["has_conflicts"] is True
    assert conflicts["conflict_count"] == 1
    assert conflicts["conflicts"][0]["overlap_minutes"] == 15


def test_describe_rrule_bilingual():
    desc = describe_rrule_bilingual("FREQ=WEEKLY;BYDAY=MO,WE;COUNT=6")
    assert "MO, WE" in desc["summary_en"]
    assert "周一、周三" in desc["summary_zh"]
    assert "共6次" in desc["summary_zh"]


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-ics-rrule-expand"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("parse_rrule", {"rrule": "FREQ=DAILY;INTERVAL=1"})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
