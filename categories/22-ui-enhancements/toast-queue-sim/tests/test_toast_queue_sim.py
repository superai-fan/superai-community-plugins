"""Unit tests for superai-toast-queue-sim."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_live_region_policy,
    handle_tool_call,
    recommend_toast_duration,
    render_timeline_svg,
    simulate_toast_queue,
)
from src.toast_queue_sim import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-toast-queue-sim"
    assert [t["name"] for t in TOOL_SPEC] == [
        "simulate_toast_queue",
        "audit_live_region_policy",
        "recommend_toast_duration",
        "render_timeline_svg",
    ]


def test_simulate_toast_queue_stacking_and_overflow() -> None:
    events = [
        {"id": "t1", "message": "One", "severity": "info", "created_ms": 0, "duration_ms": 3000},
        {"id": "t2", "message": "Two", "severity": "info", "created_ms": 100, "duration_ms": 3000},
        {"id": "t3", "message": "Three", "severity": "error", "created_ms": 200, "duration_ms": 3000},
    ]
    res = simulate_toast_queue(events, max_visible=2, dedupe_window_ms=0)
    assert res["rendered_toasts"] == 3
    assert res["metrics"]["peak_visible"] == 2
    assert res["metrics"]["had_overflow"] is True
    t3 = [r for r in res["timeline"] if r["id"] == "t3"][0]
    assert t3["shown_ms"] == 3000
    assert t3["wait_ms"] == 2800


def test_simulate_toast_queue_deduplication() -> None:
    events = [
        {"id": "s1", "message": "Saved", "severity": "success", "created_ms": 0, "duration_ms": 3000},
        {"id": "s2", "message": "Saved", "severity": "success", "created_ms": 500, "duration_ms": 3000},
        {"id": "s3", "message": "Saved", "severity": "success", "created_ms": 5000, "duration_ms": 3000},
    ]
    res = simulate_toast_queue(events, max_visible=3, dedupe_window_ms=1500)
    assert res["deduped_count"] == 1
    assert res["rendered_toasts"] == 2
    first = res["timeline"][0]
    assert first["repeat_count"] == 2
    assert first["dismiss_ms"] == 3500


def test_simulate_toast_queue_hover_pause() -> None:
    events = [{"id": "h1", "message": "Paused toast", "severity": "info", "created_ms": 0, "duration_ms": 3000}]
    res = simulate_toast_queue(events, hover_windows=[[1000, 2500]])
    row = res["timeline"][0]
    assert row["paused_ms"] == 1500
    assert row["dismiss_ms"] == 4500


def test_simulate_toast_queue_assertive_overlap_and_validation() -> None:
    events = [
        {"id": "e1", "message": "Err 1", "severity": "error", "created_ms": 0, "duration_ms": 4000},
        {"id": "e2", "message": "Err 2", "severity": "error", "created_ms": 100, "duration_ms": 4000},
    ]
    res = simulate_toast_queue(events, max_visible=3, dedupe_window_ms=0)
    assert res["metrics"]["assertive_overlaps"] == 1
    with pytest.raises(ValueError, match="max_visible"):
        simulate_toast_queue(events, max_visible=0)


def test_audit_live_region_policy_pass_and_fail() -> None:
    good = audit_live_region_policy()
    assert good["compliant"] is True
    assert good["score"] == 100

    bad = audit_live_region_policy(
        max_visible=8,
        default_duration_ms=1500,
        info_live_mode="assertive",
        pause_on_hover=False,
        steals_focus=True,
        sticky_errors=False,
        has_dismiss_button=False,
    )
    rules = {f["rule"] for f in bad["findings"]}
    assert bad["compliant"] is False
    assert {"no-focus-steal", "polite-info-live-region", "duration-too-short", "manual-dismiss"} <= rules


def test_recommend_toast_duration_en_and_cjk() -> None:
    en = recommend_toast_duration("File uploaded successfully to workspace", severity="success", has_action=True)
    assert en["aria_live"] == "polite"
    assert en["recommended_ms"] >= 5000

    zh = recommend_toast_duration("保存失败，请检查网络连接后重试", severity="error", has_action=False)
    assert zh["cjk_chars"] > 0
    assert zh["aria_live"] == "assertive"
    assert zh["sticky_recommended"] is True
    assert zh["recommended_ms"] >= 7000


def test_render_timeline_svg_zero_cdn() -> None:
    events = [
        {"id": "<a1>", "message": "First", "severity": "info", "created_ms": 0, "duration_ms": 2000},
        {"id": "a2", "message": "Second", "severity": "warning", "created_ms": 500, "duration_ms": 2000},
    ]
    res = render_timeline_svg(events, max_visible=1, dedupe_window_ms=0)
    assert res["rendered_toasts"] == 2
    assert "<svg " in res["svg"]
    assert "&lt;a1&gt;" in res["svg"]
    assert "https://" not in res["svg"]
    assert "http://" not in res["svg"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_toast_duration", {"message": "Saved", "severity": "success"})
    assert res["recommended_ms"] >= 3000
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
