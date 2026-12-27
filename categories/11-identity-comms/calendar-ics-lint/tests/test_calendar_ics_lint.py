"""Tests for calendar-ics-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import calendar_ics_lint as mod

CLEAN_ICS = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "PRODID:-//Example//Calendar//EN\r\n"
    "BEGIN:VTIMEZONE\r\n"
    "TZID:Etc/UTC\r\n"
    "END:VTIMEZONE\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-1@example.com\r\n"
    "DTSTAMP:20261226T100000Z\r\n"
    "DTSTART;TZID=Etc/UTC:20261227T100000\r\n"
    "SUMMARY:Planning Sync\r\n"
    "ORGANIZER:mailto:alice@example.com\r\n"
    "ATTENDEE;PARTSTAT=ACCEPTED:mailto:bob@example.com\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-calendar-ics-lint"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_lint_ics_calendar_pass() -> None:
    res = mod.lint_ics_calendar(CLEAN_ICS)
    assert res["verdict"] == "pass"
    assert res["event_count"] == 1


def test_lint_ics_duplicate_uid_and_missing_tz() -> None:
    bad = (
        "BEGIN:VCALENDAR\nVERSION:1.0\n"
        "BEGIN:VEVENT\nUID:dup\nDTSTART;TZID=Missing/Zone:20261227T100000\nEND:VEVENT\n"
        "BEGIN:VEVENT\nUID:dup\nDTSTART:20261228T100000Z\nEND:VEVENT\n"
        "END:VCALENDAR\n"
    )
    res = mod.lint_ics_calendar(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"INVALID_VERSION", "MISSING_PRODID", "DUPLICATE_UID", "UNDEFINED_TZID", "MISSING_DTSTAMP", "MISSING_SUMMARY"} <= codes


def test_check_vtimezone_refs() -> None:
    res = mod.check_vtimezone_refs(CLEAN_ICS)
    assert res["valid"] is True
    assert res["declared_timezones"] == ["Etc/UTC"]


def test_check_line_folding_and_fold_content() -> None:
    long_ics = "BEGIN:VCALENDAR\nDESCRIPTION:" + ("A" * 120) + "\nEND:VCALENDAR\n"
    chk = mod.check_line_folding(long_ics)
    assert chk["compliant"] is False
    assert chk["over_limit_count"] == 1

    folded = mod.fold_ics_content(long_ics)
    assert mod.check_line_folding(folded["content"])["compliant"] is True


def test_audit_attendee_hygiene() -> None:
    ics = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\n"
        "ATTENDEE;PARTSTAT=MAYBE:bob@example.com\r\n"
        "ATTENDEE;PARTSTAT=ACCEPTED:mailto:bob@example.com\r\n"
        "END:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    res = mod.audit_attendee_hygiene(ics)
    codes = {i["code"] for i in res["issues"]}
    assert {"MISSING_MAILTO", "INVALID_PARTSTAT", "DUPLICATE_ATTENDEE", "ATTENDEES_WITHOUT_ORGANIZER"} <= codes


def test_unbalanced_block_error() -> None:
    bad = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nEND:VCALENDAR\r\n"
    res = mod.lint_ics_calendar(bad)
    assert res["valid"] is False
    assert any(i["code"] == "UNBALANCED_BLOCK" for i in res["issues"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lint_ics_calendar", {"content": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "lint_ics_calendar", "--args", json.dumps({"content": CLEAN_ICS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "pass"
