"""Unit tests for superai-loading-ux-advisor."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_spinner_config,
    compute_latency_percentiles,
    generate_staged_progress_copy,
    handle_tool_call,
    recommend_loading_pattern,
)
from src.loading_ux_advisor import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-loading-ux-advisor"
    assert [t["name"] for t in TOOL_SPEC] == [
        "recommend_loading_pattern",
        "audit_spinner_config",
        "compute_latency_percentiles",
        "generate_staged_progress_copy",
    ]


def test_recommend_loading_pattern_thresholds() -> None:
    assert recommend_loading_pattern(50, 90)["pattern"] == "instant"
    assert recommend_loading_pattern(200, 350)["pattern"] == "optimistic_subtle"
    assert recommend_loading_pattern(800, 1500, layout_known=True)["pattern"] == "skeleton"
    assert recommend_loading_pattern(800, 1500, layout_known=False)["pattern"] == "inline_spinner"
    assert recommend_loading_pattern(3000, 6000, determinate=True)["pattern"] == "determinate_bar"
    assert recommend_loading_pattern(12000, 20000)["pattern"] == "background_job"


def test_audit_spinner_config_pass_and_fail() -> None:
    good = audit_spinner_config()
    assert good["healthy"] is True
    assert good["score"] == 100

    bad = audit_spinner_config(
        delay_show_ms=0,
        min_visible_ms=100,
        has_aria_busy=False,
        has_status_role=False,
        respects_reduced_motion=False,
        expected_ms=12000,
        has_cancel=False,
    )
    rules = {f["rule"] for f in bad["findings"]}
    assert bad["healthy"] is False
    assert {
        "flash-of-loader",
        "flicker-hide",
        "missing-aria-busy",
        "missing-status-role",
        "reduced-motion",
        "missing-cancel-long-task",
    } <= rules


def test_compute_latency_percentiles() -> None:
    res = compute_latency_percentiles([50, 150, 600, 1200, 3500])
    assert res["count"] == 5
    assert res["p50_ms"] == 600.0
    assert res["buckets"]["instant_le_100"] == 1
    assert res["buckets"]["slow_2500_10000"] == 1
    assert res["recommendation"]["pattern"] in {"determinate_bar", "staged_status"}


def test_generate_staged_progress_copy() -> None:
    res = generate_staged_progress_copy("Sync", expected_ms=10000)
    assert res["stage_count"] == 4
    assert res["stages"][0]["at_ms"] == 0
    assert "Sync" in res["stages"][0]["label_en"]
    assert "Sync" in res["stages"][0]["label_zh"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        recommend_loading_pattern(-10)
    with pytest.raises(ValueError, match="non-empty"):
        compute_latency_percentiles([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_loading_pattern", {"p50_ms": 40})
    assert res["pattern"] == "instant"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID


def test_cancel_recommended_on_long_tasks() -> None:
    res = recommend_loading_pattern(5000, 9500, determinate=False)
    assert res["show_cancel_recommended"] is True
    assert res["aria_busy_required"] is True
