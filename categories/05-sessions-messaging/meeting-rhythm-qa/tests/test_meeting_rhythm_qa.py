"""Tests for superai-meeting-rhythm-qa."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest = json.loads((Path(__file__).resolve().parent.parent / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-meeting-rhythm-qa"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/meeting-rhythm-qa")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_audit_maker_blocks_healthy_vs_strained() -> None:
    healthy = handle_tool("audit_maker_blocks", {"events": [{"start": "10:00", "end": "11:00"}]})["result"]
    assert healthy["maker_health"] == "healthy"
    assert healthy["longest_maker_block_min"] >= 360

    strained = handle_tool(
        "audit_maker_blocks",
        {"events": [
            {"start": "09:30", "end": "10:00"},
            {"start": "11:00", "end": "12:00"},
            {"start": "13:00", "end": "14:00"},
            {"start": "15:00", "end": "16:00"},
            {"start": "17:00", "end": "17:30"},
        ]},
    )["result"]
    assert strained["maker_health"] == "strained"
    assert strained["longest_maker_block_min"] == 60


def test_compute_role_density() -> None:
    members = [
        {"name": "Alice", "role": "engineer", "weekly_meeting_hours": 16},
        {"name": "Bob", "role": "engineer", "weekly_meeting_hours": 6},
        {"name": "Carol", "role": "manager", "weekly_meeting_hours": 20},
    ]
    res = handle_tool("compute_role_density", {"members": members})["result"]
    assert res["overloaded_count"] == 1
    assert res["by_role"]["engineer"]["count"] == 2
    assert res["by_role"]["manager"]["target_max"] == 0.6


def test_detect_meeting_streaks_and_lunch() -> None:
    events = [
        {"start": "10:00", "end": "11:00"},
        {"start": "11:00", "end": "12:00"},
        {"start": "12:05", "end": "12:45"},
    ]
    res = handle_tool("detect_meeting_streaks", {"events": events})["result"]
    assert res["streak_count"] == 1
    assert res["longest_streak_min"] == 165
    assert res["lunch_overlap"] is True


def test_suggest_rebalance_tips() -> None:
    events = [{"start": "10:00", "end": "11:00"}, {"start": "11:00", "end": "12:30"}]
    members = [{"name": "Alice", "role": "engineer", "weekly_meeting_hours": 18}]
    res = handle_tool("suggest_rebalance_tips", {"events": events, "members": members})["result"]
    areas = {t["area"] for t in res["tips"]}
    assert "fatigue_streaks" in areas
    assert "role_overload" in areas
    assert "lunch_protection" in areas


def test_render_rhythm_report_formats() -> None:
    events = [{"start": "09:30", "end": "10:30"}]
    members = [{"name": "Lin", "role": "engineer", "weekly_meeting_hours": 8}]
    md = handle_tool("render_rhythm_report", {"events": events, "members": members, "format": "markdown"})
    assert md["ok"] is True
    assert "# Team Meeting Rhythm Report" in md["result"]["markdown"]

    js = handle_tool("render_rhythm_report", {"events": events, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_empty_events_no_streaks() -> None:
    res = handle_tool("detect_meeting_streaks", {"events": []})["result"]
    assert res["streak_count"] == 0
    assert res["lunch_overlap"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("compute_role_density", {"members": []})["ok"] is False
    assert handle_tool("audit_maker_blocks", {"events": [], "workday_start_min": 700, "workday_end_min": 600})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "audit_maker_blocks", "--args", json.dumps({"events": [{"start": "10:00", "end": "10:30"}]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["maker_health"] == "healthy"
