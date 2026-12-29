"""Tests for timezone-roster-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import timezone_roster_qa as mod


def _regions() -> list[dict]:
    return [
        {"name": "APAC", "timezone": "UTC+08:00", "work_start": "09:00", "work_end": "18:00", "holidays": ["2026-12-25"]},
        {"name": "EMEA", "timezone": "UTC", "work_start": "09:00", "work_end": "18:00", "holidays": ["2026-12-25", "2026-12-26"]},
        {"name": "AMER", "timezone": "UTC-05:00", "work_start": "09:00", "work_end": "18:00", "holidays": ["2026-12-25"]},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-timezone-roster-qa"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_overlap_matrix() -> None:
    res = mod.compute_overlap_matrix(_regions())
    assert res["matrix"]["APAC"]["EMEA"] == 1.0  # 09:00-10:00 UTC
    assert res["matrix"]["EMEA"]["AMER"] == 4.0  # 14:00-18:00 UTC
    assert res["isolated_regions"] == []


def test_audit_handoff_lag_detects_gap() -> None:
    res = mod.audit_handoff_lag(_regions())
    assert res["gap_count"] == 1  # 23:00-01:00 UTC
    assert res["follow_the_sun_ready"] is False
    assert res["covered_hours"] == 22.0


def test_measure_inconvenient_equity() -> None:
    meetings = [{"start": "2026-12-26T15:00:00Z"}, {"start": "2026-12-26T02:00:00Z"}]
    attendees = [
        {"name": "APAC-Lead", "timezone": "UTC+08:00"},
        {"name": "AMER-Lead", "timezone": "UTC-05:00"},
    ]
    res = mod.measure_inconvenient_equity(meetings, attendees)
    assert res["stats"]["APAC-Lead"]["late_hits"] == 1
    assert res["stats"]["AMER-Lead"]["late_hits"] == 1
    assert res["equitable"] is True


def test_detect_holiday_collisions() -> None:
    all_out = mod.detect_holiday_collisions(_regions(), "2026-12-25")
    assert all_out["coverage_risk"] == "critical"

    partial = mod.detect_holiday_collisions(_regions(), "2026-12-26")
    assert partial["impacted_regions"] == ["EMEA"]
    assert partial["coverage_risk"] == "medium"


def test_suggest_follow_the_sun_rotation() -> None:
    res = mod.suggest_follow_the_sun_rotation(_regions())
    assert len(res["baton_sequence"]) == 3
    assert res["baton_sequence"][0]["region"] == "APAC"


def test_validation_errors() -> None:
    assert mod.handle_tool("compute_overlap_matrix", {"regions": []})["ok"] is False
    assert mod.handle_tool("detect_holiday_collisions", {"regions": _regions(), "target_date": "bad-date"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_holiday_collisions", "--args", json.dumps({"regions": _regions(), "target_date": "2026-12-26"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["collision_count"] == 1
