"""Tests for vcard-ics-bridge plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vcard_ics_bridge as mod

SAMPLE_VCF = (
    "BEGIN:VCARD\r\n"
    "VERSION:4.0\r\n"
    "UID:uid-alice-01\r\n"
    "FN:Alice Example\r\n"
    "N:Example;Alice;;;\r\n"
    "ORG:Example Org;Platform\r\n"
    "TITLE:Staff Engineer\r\n"
    "EMAIL;TYPE=work:alice@example.com\r\n"
    "TEL;TYPE=work:+1 (555) 0101\r\n"
    "NOTE:Line one\\nLine\\, two\r\n"
    " continued note\r\n"
    "END:VCARD\r\n"
)

SAMPLE_ICS = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "PRODID:-//Example//Calendar//EN\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-standup\r\n"
    "SUMMARY:Daily Standup\r\n"
    "DTSTART:20261201T090000Z\r\n"
    "DURATION:PT30M\r\n"
    "RRULE:FREQ=DAILY;COUNT=3\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-review\r\n"
    "SUMMARY:Design Review\r\n"
    "DTSTART:20261202T091500Z\r\n"
    "DTEND:20261202T100000Z\r\n"
    "LOCATION:Room A\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-cancel\r\n"
    "SUMMARY:Cancelled Sync\r\n"
    "DTSTART:20261202T090000Z\r\n"
    "DTEND:20261202T093000Z\r\n"
    "STATUS:CANCELLED\r\n"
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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-vcard-ics-bridge"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_vcard_unfolding_and_phone_normalization() -> None:
    res = mod.parse_vcard(SAMPLE_VCF)
    assert res["count"] == 1
    assert res["warnings"] == []
    c = res["contacts"][0]
    assert c["full_name"] == "Alice Example"
    assert c["structured_name"]["family"] == "Example"
    assert c["phones"][0]["normalized"] == "+1-555-0101"
    assert c["emails"][0]["valid"] is True
    assert "continued note" in c["note"]


def test_parse_vcard_validation_warnings() -> None:
    bad_vcf = "BEGIN:VCARD\nVERSION:2.1\nEMAIL:not-an-email\nTEL:abc\nEND:VCARD\n"
    res = mod.parse_vcard(bad_vcf)
    codes = {w["code"] for w in res["warnings"]}
    assert "INVALID_VERSION" in codes
    assert "MISSING_FN" in codes
    assert "MISSING_UID" in codes
    assert "INVALID_EMAIL" in codes
    assert "INVALID_PHONE" in codes


def test_parse_ics_daily_rrule_and_duration() -> None:
    res = mod.parse_ics(SAMPLE_ICS)
    assert res["base_event_count"] == 3
    assert res["expanded_event_count"] == 5
    standups = [e for e in res["events"] if e["uid"] == "evt-standup"]
    assert len(standups) == 3
    assert standups[0]["duration_minutes"] == 30.0


def test_parse_ics_weekly_byday_and_monthly() -> None:
    ics = (
        "BEGIN:VCALENDAR\nVERSION:2.0\n"
        "BEGIN:VEVENT\nUID:w1\nSUMMARY:MWF\nDTSTART:20261207T100000Z\nDTEND:20261207T103000Z\n"
        "RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=4\nEND:VEVENT\n"
        "BEGIN:VEVENT\nUID:m1\nSUMMARY:Monthly\nDTSTART:20260131T120000Z\nDTEND:20260131T130000Z\n"
        "RRULE:FREQ=MONTHLY;COUNT=2\nEND:VEVENT\n"
        "END:VCALENDAR\n"
    )
    res = mod.parse_ics(ics)
    assert res["expanded_event_count"] == 6
    monthly = [e for e in res["events"] if e["uid"] == "m1"]
    assert monthly[1]["start"].startswith("2026-02-28")


def test_detect_conflicts_overlap_and_buffer() -> None:
    res = mod.detect_conflicts(SAMPLE_ICS)
    assert res["has_conflicts"] is True
    assert res["conflict_count"] == 1
    assert res["conflicts"][0]["kind"] == "hard_overlap"
    assert res["conflicts"][0]["overlap_minutes"] == 15.0

    tight = (
        "BEGIN:VCALENDAR\nVERSION:2.0\n"
        "BEGIN:VEVENT\nUID:a\nSUMMARY:A\nDTSTART:20261201T100000Z\nDTEND:20261201T103000Z\nEND:VEVENT\n"
        "BEGIN:VEVENT\nUID:b\nSUMMARY:B\nDTSTART:20261201T103500Z\nDTEND:20261201T110000Z\nEND:VEVENT\n"
        "END:VCALENDAR\n"
    )
    buf_res = mod.detect_conflicts(tight, buffer_minutes=10)
    assert buf_res["conflicts"][0]["kind"] == "buffer_violation"
    assert buf_res["conflicts"][0]["gap_minutes"] == 5.0


def test_export_contacts_and_events_csv() -> None:
    ccsv = mod.export_contacts_csv(SAMPLE_VCF)
    assert ccsv["row_count"] == 1
    assert "uid,full_name,org,title,primary_email,primary_phone,version" in ccsv["csv"]
    assert "+1-555-0101" in ccsv["csv"]

    ecsv = mod.export_events_csv(SAMPLE_ICS)
    assert ecsv["row_count"] == 5
    assert "Design Review" in ecsv["csv"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_vcard", {"content": ""})["ok"] is False
    assert mod.handle_tool("detect_conflicts", {"content": SAMPLE_ICS, "buffer_minutes": -1})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "parse_ics", "--args", json.dumps({"content": SAMPLE_ICS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["expanded_event_count"] == 5
