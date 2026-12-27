"""Tests for superai-agenda-timer-coach."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == PLUGIN_ID == "superai-agenda-timer-coach"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/agenda-timer-coach")
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_analyze_agenda_pacing_with_buffer_and_skipped() -> None:
    items = [
        {"title": "Check-in", "planned_min": 5, "actual_min": 5},
        {"title": "API Spec", "planned_min": 15, "actual_min": 25},
        {"title": "Wrap-up", "planned_min": 10, "actual_min": 0},
    ]
    res = handle_tool("analyze_agenda_pacing", {"items": items, "buffer_min": 5})
    assert res["ok"] is True
    data = res["result"]
    assert data["total_planned_min"] == 30.0
    assert data["total_actual_min"] == 30.0
    assert data["counts"]["overrun"] == 1
    assert data["counts"]["skipped"] == 1
    assert data["counts"]["on_time"] == 1
    assert data["worst_overrun_item"] == "API Spec"
    assert 0 <= data["adherence_score"] < 100


def test_compute_speaker_gini_dominated_vs_balanced() -> None:
    dom_turns = [
        {"speaker": "Alice", "duration_sec": 600},
        {"speaker": "Bob", "duration_sec": 60},
        {"speaker": "Carol", "duration_sec": 40},
    ]
    dom = handle_tool(
        "compute_speaker_gini",
        {"turns": dom_turns, "invited_speakers": ["Alice", "Bob", "Carol", "Dan"]},
    )["result"]
    assert dom["balance_status"] == "dominated"
    assert dom["gini"] > 0.5
    assert dom["silent_attendees"] == ["Dan"]
    assert dom["silent_ratio"] == 0.25

    bal_turns = [
        {"speaker": "Alice", "duration_sec": 120},
        {"speaker": "Bob", "duration_sec": 120},
        {"speaker": "Carol", "duration_sec": 120},
    ]
    bal = handle_tool("compute_speaker_gini", {"turns": bal_turns})["result"]
    assert bal["balance_status"] == "balanced"
    assert bal["gini"] == 0.0
    assert bal["normalized_entropy"] == 1.0


def test_compute_speaker_gini_text_estimation_bilingual() -> None:
    turns = [
        {"speaker": "Lin", "text": "今天我们先同步一下接口联调进度和发布风险点，请大家补充。"},
        {"speaker": "Sam", "text": "We completed load testing on staging and latency stayed under budget."},
    ]
    res = handle_tool("compute_speaker_gini", {"turns": turns})
    assert res["ok"] is True
    assert res["result"]["estimation_modes"] == ["estimated_text"]
    assert res["result"]["total_duration_sec"] > 0


def test_detect_overrun_causes_flags_patterns() -> None:
    items = [
        {
            "title": "Database Migration",
            "planned_min": 10,
            "actual_min": 20,
            "notes": "Still debating rollback strategy, also went off-topic on CI fees.",
        },
        {
            "title": "Demo",
            "planned_min": 10,
            "actual_min": 15,
            "notes": "Screen share failed and demo failed during live walkthrough.",
        },
        {
            "title": "Quick Note",
            "planned_min": 5,
            "actual_min": 5,
        },
    ]
    res = handle_tool("detect_overrun_causes", {"items": items, "late_start_min": 4})
    assert res["ok"] is True
    data = res["result"]
    assert data["overrun_item_count"] == 2
    assert "late_start" in data["cause_counts"]
    assert "unresolved_debate" in data["cause_counts"]
    assert "off_topic_tangent" in data["cause_counts"]
    assert "technical_blocker" in data["cause_counts"]


def test_score_recap_quality_strong_and_weak() -> None:
    items = [{"title": "Release Scope"}, {"title": "Load Testing"}]
    strong_text = (
        "Release Scope: Decided to ship v2.1 without experimental flags. "
        "Action item: @Alice owner: Alice will update docs by 2026-12-30. "
        "Load Testing ran over 5 min so deferred tuning to parking lot."
    )
    strong = handle_tool(
        "score_recap_quality",
        {"recap_text": strong_text, "items": items, "has_overrun": True},
    )["result"]
    assert strong["score"] >= 85
    assert strong["overrun_acknowledged"] is True
    assert strong["covered_items"] == ["Release Scope", "Load Testing"]

    weak = handle_tool(
        "score_recap_quality",
        {"recap_text": "Good chat today, thanks all.", "items": items, "has_overrun": True},
    )["result"]
    assert weak["score"] < 40
    assert len(weak["coaching"]) >= 3


def test_render_pacing_report_markdown_and_json() -> None:
    items = [{"title": "Metrics", "planned_min": 10, "actual_min": 14, "notes": "有点跑题"}]
    turns = [
        {"speaker": "Mei", "duration_min": 10},
        {"speaker": "Tom", "duration_min": 4},
    ]
    md = handle_tool(
        "render_pacing_report",
        {"items": items, "turns": turns, "recap_text": "Metrics deferred. @Mei will follow up Friday.", "format": "markdown"},
    )
    assert md["ok"] is True
    assert "# Meeting Pacing Coaching Report" in md["result"]["markdown"]
    assert "## Speaker Balance" in md["result"]["markdown"]

    js = handle_tool("render_pacing_report", {"items": items, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"
    assert "pacing" in js["result"]["report"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown_tool", {})["ok"] is False
    assert handle_tool("analyze_agenda_pacing", {"items": []})["ok"] is False
    assert handle_tool("compute_speaker_gini", {"turns": []})["ok"] is False
    assert handle_tool("render_pacing_report", {"items": [{"title": "A", "planned_min": 5, "actual_min": 5}], "format": "xml"})["ok"] is False

    rc = main(["--list-tools"])
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    rc2 = main([
        "--tool",
        "analyze_agenda_pacing",
        "--args",
        json.dumps({"items": [{"title": "Intro", "planned_min": 5, "actual_min": 5}]}),
    ])
    assert rc2 == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["result"]["adherence_score"] == 100.0
