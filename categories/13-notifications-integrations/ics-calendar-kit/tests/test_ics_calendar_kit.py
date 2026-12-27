"""Tests for ics-calendar-kit plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import ics_calendar_kit as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ics-calendar-kit"
    assert manifest["category"] == "通知与集成"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_generate_and_parse_roundtrip() -> None:
    gen = mod.handle_tool(
        "generate_ics",
        {
            "calendar_name": "Team Sync",
            "events": [
                {
                    "summary": "Release Review; Phase 1, Go/No-Go",
                    "description": "Line 1\nLine 2 with extra details to test RFC 5545 folding cleanly across multiple octets.",
                    "location": "Room A",
                    "start": "2026-12-28T09:00:00Z",
                    "end": "2026-12-28T10:00:00Z",
                    "rrule": "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4",
                }
            ],
        },
    )
    assert gen["ok"] is True
    ics_text = gen["result"]["ics_text"]
    assert "BEGIN:VCALENDAR" in ics_text
    assert "SUMMARY:Release Review\\; Phase 1\\, Go/No-Go" in ics_text

    parsed = mod.handle_tool("parse_ics", {"ics_text": ics_text})
    assert parsed["ok"] is True
    assert parsed["result"]["calendar_name"] == "Team Sync"
    ev = parsed["result"]["events"][0]
    assert ev["summary"] == "Release Review; Phase 1, Go/No-Go"
    assert ev["description"].startswith("Line 1\nLine 2")
    assert ev["rrule"] == "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4"


def test_expand_weekly_byday_and_conflicts() -> None:
    resp = mod.handle_tool(
        "expand_agenda",
        {
            "window_start": "2026-12-28T00:00:00Z",
            "window_end": "2027-01-04T00:00:00Z",
            "utc_offset_minutes": 480,
            "events": [
                {
                    "summary": "Standup",
                    "start": "2026-12-28T01:00:00Z",
                    "end": "2026-12-28T01:30:00Z",
                    "rrule": "FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=3",
                },
                {
                    "summary": "Architecture Sync",
                    "start": "2026-12-30T01:15:00Z",
                    "end": "2026-12-30T02:00:00Z",
                },
            ],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["occurrence_count"] == 4
    assert res["conflict_count"] == 1
    assert res["conflicts"][0]["overlap_minutes"] == 15
    assert "+08:00" in res["agenda"][0]["start"]


def test_expand_monthly_recurrence_handles_month_end() -> None:
    resp = mod.handle_tool(
        "expand_agenda",
        {
            "window_start": "2026-01-01T00:00:00Z",
            "window_end": "2026-04-01T00:00:00Z",
            "events": [
                {
                    "summary": "Monthly Close",
                    "start": "2026-01-31T08:00:00Z",
                    "end": "2026-01-31T09:00:00Z",
                    "rrule": "FREQ=MONTHLY;COUNT=3",
                }
            ],
        },
    )
    assert resp["ok"] is True
    dates = [item["start"][:10] for item in resp["result"]["agenda"]]
    assert dates == ["2026-01-31", "2026-02-28", "2026-03-31"]


def test_expand_daily_with_until() -> None:
    resp = mod.handle_tool(
        "expand_agenda",
        {
            "window_start": "2026-12-28T00:00:00Z",
            "window_end": "2027-01-10T00:00:00Z",
            "events": [
                {
                    "summary": "Check-in",
                    "start": "2026-12-28T10:00:00Z",
                    "end": "2026-12-28T10:15:00Z",
                    "rrule": "FREQ=DAILY;INTERVAL=2;UNTIL=20270101T120000Z",
                }
            ],
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["occurrence_count"] == 3


def test_validation_errors() -> None:
    assert mod.handle_tool("parse_ics", {"ics_text": "NOT A CALENDAR"})["ok"] is False
    assert mod.handle_tool(
        "generate_ics",
        {"events": [{"summary": "Bad", "start": "2026-12-28T12:00:00Z", "end": "2026-12-28T10:00:00Z"}]},
    )["ok"] is False
    assert mod.handle_tool(
        "expand_agenda",
        {"window_start": "2026-12-29T00:00:00Z", "window_end": "2026-12-28T00:00:00Z", "events": []},
    )["ok"] is False
    assert mod.handle_tool("nope", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-ics-calendar-kit"

    rc = mod.main([
        "--tool",
        "generate_ics",
        "--args",
        json.dumps({"events": [{"summary": "Demo", "start": "2026-12-28T09:00:00Z"}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "BEGIN:VEVENT" in out["result"]["ics_text"]
