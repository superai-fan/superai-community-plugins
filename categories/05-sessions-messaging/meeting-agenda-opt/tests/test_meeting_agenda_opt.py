"""Tests for superai-meeting-agenda-opt."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-meeting-agenda-opt"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/meeting-agenda-opt")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_detect_series_overlap() -> None:
    series = [
        {"name": "API Sync", "attendees": ["Alice", "Bob", "Carol"], "topics": ["api", "latency"]},
        {"name": "API Perf Review", "attendees": ["Alice", "Bob", "Carol"], "topics": ["api", "latency", "p95"]},
        {"name": "Design Critique", "attendees": ["Dan", "Eve"], "topics": ["typography", "color"]},
    ]
    res = handle_tool("detect_series_overlap", {"series": series, "min_overlap": 0.45})["result"]
    assert res["overlap_count"] == 1
    assert res["overlap_pairs"][0]["attendee_overlap"] == 1.0


def test_measure_calendar_fragmentation() -> None:
    events = [
        {"start": "09:30", "end": "10:00"},
        {"start": "10:30", "end": "11:00"},
        {"start": "11:30", "end": "12:00"},
        {"start": "13:00", "end": "13:30"},
    ]
    res = handle_tool("measure_calendar_fragmentation", {"events": events})["result"]
    assert res["meeting_hours"] == 2.0
    assert res["fragmented_gap_min"] >= 90
    assert res["focus_block_count"] >= 1


def test_find_async_candidates() -> None:
    series = [
        {"name": "Weekly Status Update", "duration_min": 30, "cadence_per_month": 4, "attendees": ["Alice", "Bob", "Carol"]},
        {"name": "Architecture Design Review", "duration_min": 60, "cadence_per_month": 2, "attendees": ["Alice", "Bob"]},
    ]
    res = handle_tool("find_async_candidates", {"series": series})["result"]
    assert res["candidate_count"] == 1
    assert res["candidates"][0]["name"] == "Weekly Status Update"
    assert res["total_est_savings_hours"] > 0


def test_plan_series_consolidation() -> None:
    series = [
        {"name": "Backend Sync", "duration_min": 60, "cadence_per_month": 4, "attendees": ["Alice", "Bob"], "topics": ["backend", "cache"]},
        {"name": "Backend Cache Check", "duration_min": 30, "cadence_per_month": 4, "attendees": ["Alice", "Bob"], "topics": ["backend", "cache"]},
        {"name": "Team FYI Status", "duration_min": 30, "cadence_per_month": 4, "attendees": ["Carol", "Dan"]},
    ]
    res = handle_tool("plan_series_consolidation", {"series": series, "min_overlap": 0.50})["result"]
    assert res["action_count"] >= 2
    assert res["est_monthly_hours_saved"] > 0
    actions = {a["action"] for a in res["actions"]}
    assert "merge_series" in actions
    assert "convert_to_async" in actions


def test_render_consolidation_report_formats() -> None:
    series = [{"name": "Weekly Status Sync", "duration_min": 30, "cadence_per_month": 4, "attendees": ["Alice", "Bob"]}]
    events = [{"start": "10:00", "end": "10:30"}]
    md = handle_tool("render_consolidation_report", {"series": series, "events": events, "format": "markdown"})
    assert md["ok"] is True
    assert "# Meeting Consolidation Report" in md["result"]["markdown"]
    assert "Calendar Fragmentation" in md["result"]["markdown"]

    js = handle_tool("render_consolidation_report", {"series": series, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_zero_events_calendar_is_healthy() -> None:
    res = handle_tool("measure_calendar_fragmentation", {"events": []})["result"]
    assert res["fragmentation_score"] == 0.0
    assert res["health"] == "healthy"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("detect_series_overlap", {"series": []})["ok"] is False
    assert handle_tool("measure_calendar_fragmentation", {"events": [], "workday_start_min": 600, "workday_end_min": 500})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "find_async_candidates", "--args", json.dumps({"series": [{"name": "周报状态同步", "attendees": ["Lin"]}]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["candidate_count"] == 1
