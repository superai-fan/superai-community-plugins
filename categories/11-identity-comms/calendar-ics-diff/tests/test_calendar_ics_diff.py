"""Tests for calendar-ics-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import calendar_ics_diff as mod

OLD_ICS = "\r\n".join([
    "BEGIN:VCALENDAR",
    "BEGIN:VEVENT",
    "UID:e1",
    "SUMMARY:Weekly Sync",
    "DTSTART:20261228T090000Z",
    "DTEND:20261228T100000Z",
    "ATTENDEE:mailto:alice@example.com",
    "ATTENDEE:mailto:bob@example.com",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "UID:e2",
    "SUMMARY:Old Review",
    "DTSTART:20261229T140000Z",
    "DTEND:20261229T150000Z",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "UID:e3",
    "SUMMARY:Unchanged",
    "DTSTART:20261230T100000Z",
    "DTEND:20261230T103000Z",
    "END:VEVENT",
    "END:VCALENDAR",
])

NEW_ICS = "\r\n".join([
    "BEGIN:VCALENDAR",
    "BEGIN:VEVENT",
    "UID:e1",
    "SUMMARY:Weekly Sync",
    "DTSTART:20261228T103000Z",
    "DTEND:20261228T110000Z",
    "ATTENDEE:mailto:alice@example.com",
    "ATTENDEE:mailto:carol@example.com",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "UID:e2",
    "SUMMARY:Old Review",
    "STATUS:CANCELLED",
    "DTSTART:20261229T140000Z",
    "DTEND:20261229T150000Z",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "UID:e3",
    "SUMMARY:Unchanged",
    "DTSTART:20261230T100000Z",
    "DTEND:20261230T103000Z",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "UID:e4",
    "SUMMARY:Kickoff",
    "DTSTART:20261231T080000Z",
    "DTEND:20261231T090000Z",
    "END:VEVENT",
    "END:VCALENDAR",
])


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-calendar-ics-diff"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_parse_ics_events() -> None:
    res = mod.parse_ics_events(OLD_ICS)
    assert res["event_count"] == 3
    assert res["events"]["e1"]["attendees"] == ["alice@example.com", "bob@example.com"]


def test_diff_ics_calendars() -> None:
    diff = mod.diff_ics_calendars(OLD_ICS, NEW_ICS)
    assert diff["counts"]["added"] == 1
    assert diff["counts"]["cancelled"] == 1
    assert diff["counts"]["rescheduled"] == 1
    assert diff["counts"]["unchanged"] == 1


def test_summarize_time_shifts() -> None:
    res = mod.summarize_time_shifts(OLD_ICS, NEW_ICS)
    assert res["shift_count"] == 1
    assert res["shifts"][0]["start_shift_minutes"] == 90
    assert res["shifts"][0]["duration_delta_minutes"] == -30


def test_detect_attendee_churn() -> None:
    churn = mod.detect_attendee_churn(OLD_ICS, NEW_ICS)
    assert churn["events_with_churn"] == 1
    assert churn["churn"][0]["added"] == ["carol@example.com"]
    assert churn["churn"][0]["removed"] == ["bob@example.com"]


def test_render_diff_markdown() -> None:
    md = mod.render_diff_markdown(OLD_ICS, NEW_ICS, title="Schedule Changelog")
    assert "# Schedule Changelog" in md["content"]
    assert "`e1`" in md["content"]
    assert "Cancelled UIDs: e2" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("parse_ics_events", {"ics_text": "   "})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "diff_ics_calendars", "--args", json.dumps({"old_ics": OLD_ICS, "new_ics": NEW_ICS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["counts"]["added"] == 1
