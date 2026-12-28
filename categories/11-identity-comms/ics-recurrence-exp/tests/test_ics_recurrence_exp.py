"""Tests for ics-recurrence-exp plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ics_recurrence_exp as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ics-recurrence-exp"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_and_validate_rrule() -> None:
    parsed = mod.parse_rrule("RRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=3")
    assert parsed["fields"]["FREQ"] == "MONTHLY"
    assert parsed["fields"]["BYDAY"][0] == {"raw": "-1FR", "ordinal": -1, "day": "FR"}

    both = mod.validate_rrule("FREQ=DAILY;COUNT=5;UNTIL=20261231T000000Z")
    assert both["valid"] is False
    assert any(i["code"] == "COUNT_AND_UNTIL_BOTH" for i in both["issues"])

    unbounded = mod.validate_rrule("FREQ=WEEKLY;INTERVAL=1")
    assert unbounded["valid"] is True
    assert unbounded["infinite"] is True


def test_expand_monthly_ordinal_and_exdate() -> None:
    res = mod.expand_rrule(
        dtstart="2026-01-01T09:00:00",
        rrule_str="FREQ=MONTHLY;BYDAY=2TU;COUNT=3",
        exdates=["2026-02-10T09:00:00+00:00"],
    )
    assert res["count"] == 2
    assert res["excluded_count"] == 1
    assert any(o.startswith("2026-01-13") for o in res["occurrences"])
    assert any(o.startswith("2026-03-10") for o in res["occurrences"])


def test_expand_yearly_bymonth_and_weekly_byday() -> None:
    wk = mod.expand_rrule("2026-12-07T10:00:00", "FREQ=WEEKLY;BYDAY=MO,FR;COUNT=4")
    assert wk["count"] == 4

    yr = mod.expand_rrule("2026-03-15T08:00:00", "FREQ=YEARLY;BYMONTH=3,9;BYMONTHDAY=15;COUNT=4")
    assert yr["count"] == 4
    assert yr["occurrences"][1].startswith("2026-09-15")


def test_describe_rrule_human_bilingual() -> None:
    desc = mod.describe_rrule_human("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE;COUNT=6")
    assert "Every 2 weeks" in desc["en"]
    assert "每 2 周" in desc["zh"]


def test_check_exdate_coverage_orphan() -> None:
    cov = mod.check_exdate_coverage(
        dtstart="2026-12-01T09:00:00",
        rrule_str="FREQ=DAILY;COUNT=3",
        exdates=["2026-12-02T09:00:00+00:00", "2026-12-20T09:00:00+00:00"],
    )
    assert len(cov["matched_exdates"]) == 1
    assert len(cov["orphan_exdates"]) == 1
    assert cov["all_exdates_matched"] is False


def test_invalid_timezone_and_rule_errors() -> None:
    assert mod.handle_tool("expand_rrule", {"dtstart": "2026-12-01T09:00:00", "rrule_str": "FREQ=HOURLY"})["ok"] is False
    assert mod.handle_tool("expand_rrule", {"dtstart": "2026-12-01T09:00:00", "rrule_str": "FREQ=DAILY;COUNT=1", "timezone_name": "Invalid/Zone"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"dtstart": "2026-12-01T09:00:00", "rrule_str": "FREQ=DAILY;COUNT=3"})
    assert mod.main(["--tool", "expand_rrule", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 3
