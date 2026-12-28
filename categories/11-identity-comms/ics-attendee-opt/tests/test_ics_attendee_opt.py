"""Tests for ics-attendee-opt plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ics_attendee_opt as mod


def _global_team() -> list[dict]:
    return [
        {"name": "sf", "tz_offset": -8},
        {"name": "berlin", "tz_offset": 1},
        {"name": "tokyo", "tz_offset": 9},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ics-attendee-opt"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_score_meeting_slot() -> None:
    slot = mod.score_meeting_slot(_global_team(), 14)
    by_name = {a["name"]: a for a in slot["attendees"]}
    assert by_name["sf"]["local_hour"] == 6
    assert by_name["berlin"]["local_hour"] == 15
    assert by_name["tokyo"]["local_hour"] == 23
    assert by_name["tokyo"]["tier"] == "graveyard"


def test_find_best_single_slot() -> None:
    team = [{"name": "ny", "tz_offset": -5}, {"name": "london", "tz_offset": 0}]
    best = mod.find_best_single_slot(team)
    assert best["best_slot"]["total_pain"] == 0.0
    assert 14 <= best["best_hour_utc"] <= 16


def test_build_rotation_schedule_improves_fairness() -> None:
    rot = mod.build_rotation_schedule(_global_team(), weeks=4)
    assert rot["weeks"] == 4
    assert rot["distinct_hours_used"] >= 2
    fixed = mod.audit_pain_distribution(_global_team(), [14, 14, 14, 14])
    assert rot["equity_gini"] < fixed["gini"]


def test_audit_pain_distribution_flags_chronic() -> None:
    bad = mod.audit_pain_distribution(_global_team(), [14, 14, 14, 14])
    assert bad["fair"] is False
    assert "tokyo" in bad["chronic_burden_attendees"]


def test_render_fairness_markdown() -> None:
    md = mod.render_fairness_markdown(_global_team(), weeks=3, title="Global Standup")
    assert "# Global Standup" in md["content"]
    assert "| 1 |" in md["content"]
    assert "Equity Gini:" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("score_meeting_slot", {"attendees": [], "hour_utc": 10})["ok"] is False
    assert mod.handle_tool("build_rotation_schedule", {"attendees": _global_team(), "weeks": 50})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "find_best_single_slot", "--args", json.dumps({"attendees": _global_team()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "best_hour_utc" in out["result"]
