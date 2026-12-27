"""Tests for duration-tz-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import duration_tz_calc as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-duration-tz-calc"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_iso_and_human_durations() -> None:
    res = mod.parse_iso_duration("P1DT2H30M")
    assert res["total_seconds"] == 95400.0
    assert res["normalized_iso"] == "P1DT2H30M"
    assert res["human"] == "1d 2h 30m"

    human = mod.parse_iso_duration("2 weeks 3 days 4h 15m")
    assert human["total_days"] == 17.0 + 4.25 / 24.0 or abs(human["total_seconds"] - (17 * 86400 + 15300)) < 0.01

    neg = mod.parse_iso_duration("-PT45M")
    assert neg["negative"] is True and neg["total_minutes"] == -45.0


def test_duration_math_operations() -> None:
    added = mod.duration_math("add", ["PT1H30M", "45m", "P1D"])
    assert added["iso"] == "P1DT2H15M"

    sub = mod.duration_math("subtract", ["PT3H", "PT45M"])
    assert sub["human"] == "2h 15m"

    scaled = mod.duration_math("scale", ["PT20M"], factor=3)
    assert scaled["iso"] == "PT1H"

    cmp_res = mod.duration_math("compare", ["P1D", "PT24H"])
    assert cmp_res["relation"] == "equal"


def test_add_business_days_with_holidays() -> None:
    # 2026-01-02 is Friday; +1 business day -> Monday 2026-01-05 (or Tuesday if Jan 5 is holiday)
    res = mod.add_business_days("2026-01-02", days=1, holidays=["2026-01-05"])
    assert res["result_date"] == "2026-01-06"
    assert res["skipped_weekends"] == 2
    assert res["skipped_holidays"] == 1

    cnt = mod.add_business_days("2026-01-01", end_date="2026-01-08", holidays=["2026-01-02"])
    assert cnt["business_days"] == 4


def test_convert_timezone_dst_and_offsets() -> None:
    res = mod.convert_timezone("2026-07-01T12:00:00Z", ["Asia/Shanghai", "America/New_York", "+05:30"])
    by_tz = {c["timezone"]: c for c in res["conversions"]}
    assert by_tz["Asia/Shanghai"]["utc_offset"] == "+08:00"
    assert by_tz["Asia/Shanghai"]["time"] == "20:00:00"
    assert by_tz["America/New_York"]["utc_offset"] == "-04:00"
    assert by_tz["America/New_York"]["is_dst"] is True
    assert by_tz["+05:30"]["time"] == "17:30:00"


def test_find_meeting_overlap_across_zones() -> None:
    res = mod.find_meeting_overlap(
        "2026-06-15",
        ["Asia/Shanghai", "Europe/London"],
        work_start=9,
        work_end=18,
        duration_minutes=60,
        step_minutes=60,
    )
    assert res["has_overlap"] is True
    assert res["slot_count"] == 2
    # 08:00 UTC -> 16:00 Shanghai / 09:00 London
    assert res["slots"][0]["local_times"]["Asia/Shanghai"] == "16:00-17:00"
    assert res["slots"][0]["local_times"]["Europe/London"] == "09:00-10:00"


def test_find_meeting_overlap_none_when_disjoint() -> None:
    res = mod.find_meeting_overlap(
        "2026-06-15",
        ["Asia/Shanghai", "America/Los_Angeles"],
        work_start=9,
        work_end=17,
        duration_minutes=60,
    )
    assert res["has_overlap"] is False
    assert res["slot_count"] == 0


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("parse_iso_duration", {"duration": "not-a-duration"})["ok"] is False
    assert mod.handle_tool("convert_timezone", {"timestamp": "2026-01-01T00:00:00Z", "target_tzs": ["Mars/Olympus"]})["ok"] is False
    assert mod.handle_tool("add_business_days", {"start_date": "bad-date", "days": 2})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("parse_iso_duration", {"duration": "PT90M"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "parse_iso_duration"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"duration": "P1DT1H"})
    assert mod.main(["--tool", "parse_iso_duration", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_hours"] == 25.0
