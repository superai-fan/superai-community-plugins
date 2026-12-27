"""Unit tests for cron-tz-scheduler."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_dst_hazards,
    explain_cron_expression,
    find_maintenance_windows,
    handle_tool_call,
    next_cron_runs,
)
from src.cron_tz_scheduler import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cron-tz-scheduler"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "explain_cron_expression",
        "next_cron_runs",
        "detect_dst_hazards",
        "find_maintenance_windows",
    }


def test_explain_cron_expression_macro_and_names() -> None:
    daily = explain_cron_expression("@daily")
    assert daily["valid"] is True
    assert daily["normalized"] == "0 0 * * *"

    named = explain_cron_expression("0 9 * JAN MON-FRI")
    assert named["fields"]["month"] == [1]
    assert named["fields"]["dow"] == [1, 2, 3, 4, 5]


def test_explain_cron_expression_rejects_invalid() -> None:
    with pytest.raises(ValueError, match="Expected 5"):
        explain_cron_expression("0 9 * *")
    with pytest.raises(ValueError, match="out of bounds"):
        explain_cron_expression("99 9 * * *")


def test_next_cron_runs_projections() -> None:
    out = next_cron_runs(
        "0 9 * * *",
        timezone_name="Asia/Shanghai",
        start_iso="2026-06-01T00:00:00Z",
        count=3,
        display_timezones=["UTC", "Europe/London"],
    )
    assert out["run_count"] == 3
    assert out["runs"][0]["local_iso"].startswith("2026-06-01T09:00:00+08:00")
    assert out["runs"][0]["utc_iso"].startswith("2026-06-01T01:00:00+00:00")
    assert "Europe/London" in out["runs"][0]["projections"]


def test_detect_dst_hazards_spring_forward_skip() -> None:
    # America/New_York springs forward on 2026-03-08 02:00 -> 03:00
    hazards = detect_dst_hazards(
        "30 2 * * *",
        timezone_name="America/New_York",
        start_date="2026-03-07",
        days=4,
    )
    assert hazards["has_hazards"] is True
    assert hazards["skipped_count"] == 1
    assert hazards["skipped"][0]["local_time"] == "2026-03-08 02:30"


def test_detect_dst_hazards_fall_back_ambiguous() -> None:
    # America/New_York falls back on 2026-11-01 02:00 -> 01:00
    hazards = detect_dst_hazards(
        "30 1 * * *",
        timezone_name="America/New_York",
        start_date="2026-10-31",
        days=4,
    )
    assert hazards["has_hazards"] is True
    assert hazards["ambiguous_count"] == 1
    assert len(hazards["ambiguous"][0]["utc_occurrences"]) == 2


def test_find_maintenance_windows_picks_low_impact() -> None:
    regions = [
        {"name": "APAC", "timezone": "Asia/Shanghai", "work_start_hour": 9, "work_end_hour": 18, "weight": 1.0},
        {"name": "EU", "timezone": "Europe/London", "work_start_hour": 9, "work_end_hour": 18, "weight": 1.0},
    ]
    res = find_maintenance_windows(regions, duration_hours=2, reference_date="2026-06-15", top_k=3)
    assert res["best_window"]["impact_score"] == 0.0
    assert len(res["top_windows"]) == 3


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("explain_cron_expression", {"expression": "*/15 * * * *"})
    assert len(res["fields"]["minute"]) == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
