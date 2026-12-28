"""Unit tests for mobile-perf-budget."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_cold_start,
    audit_bundle_size,
    audit_frame_budget,
    diff_perf_baselines,
    handle_tool_call,
)
from src.mobile_perf_budget import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-perf-budget"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_bundle_size",
        "analyze_cold_start",
        "audit_frame_budget",
        "diff_perf_baselines",
    }


def test_audit_bundle_size_pass_and_regression() -> None:
    mods = [
        {"name": "core", "category": "code", "bytes": 4_000_000},
        {"name": "media", "category": "assets", "bytes": 3_000_000},
    ]
    ok = audit_bundle_size(mods, total_budget_bytes=10_000_000, category_budgets={"assets": 4_000_000})
    assert ok["passed"] is True
    assert ok["headroom_bytes"] == 3_000_000

    base = [
        {"name": "core", "category": "code", "bytes": 3_000_000},
        {"name": "media", "category": "assets", "bytes": 2_500_000},
    ]
    reg = audit_bundle_size(mods, total_budget_bytes=10_000_000, baseline_modules=base, max_growth_pct=5.0)
    assert reg["passed"] is False
    assert reg["growth_pct"] > 5.0
    assert len(reg["regressed_modules"]) == 2


def test_analyze_cold_start_blockers() -> None:
    spans = [
        {"name": "runtime_init", "duration_ms": 180, "main_thread": True},
        {"name": "db_migrate", "duration_ms": 420, "main_thread": True},
        {"name": "prefetch", "duration_ms": 600, "main_thread": False},
    ]
    res = analyze_cold_start(spans, budget_ms=1000, blocker_threshold_ms=250)
    assert res["passed"] is False
    assert res["main_thread_total_ms"] == 600.0
    assert res["background_total_ms"] == 600.0
    assert res["blockers"][0]["name"] == "db_migrate"


def test_audit_frame_budget_60hz_and_120hz() -> None:
    smooth = [6.0, 7.2, 6.8, 7.5, 7.9, 6.4]
    ok120 = audit_frame_budget(smooth, target_hz=120)
    assert ok120["passed"] is True
    assert ok120["dropped_frames"] == 0

    janky = [10.0, 12.0, 14.0, 22.0, 35.0, 11.0]
    bad60 = audit_frame_budget(janky, target_hz=60, max_jank_pct=5.0)
    assert bad60["passed"] is False
    assert bad60["dropped_frames"] == 2
    assert bad60["severe_jank_frames"] == 1


def test_audit_frame_budget_invalid_hz() -> None:
    with pytest.raises(ValueError, match="Unsupported target_hz"):
        audit_frame_budget([10.0], target_hz=75)


def test_diff_perf_baselines_pass_and_block() -> None:
    base = {"bundle_bytes": 10_000_000, "cold_start_ms": 1000, "p95_frame_ms": 12.0}
    good = {"bundle_bytes": 10_200_000, "cold_start_ms": 1020, "p95_frame_ms": 12.3}
    assert diff_perf_baselines(base, good)["gate_decision"] == "PASS"

    bad = {"bundle_bytes": 12_000_000, "cold_start_ms": 1050, "p95_frame_ms": 15.0}
    res = diff_perf_baselines(base, bad)
    assert res["gate_decision"] == "BLOCK"
    assert set(res["regressions"]) == {"bundle_bytes", "p95_frame_ms"}


def test_analyze_cold_start_happy_path() -> None:
    spans = [{"name": "init", "duration_ms": 120, "main_thread": True}, {"name": "render", "duration_ms": 90, "main_thread": True}]
    res = analyze_cold_start(spans, budget_ms=500, blocker_threshold_ms=200)
    assert res["passed"] is True
    assert res["headroom_ms"] == 290.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_frame_budget", {"frame_times_ms": [8.0, 9.0, 10.0], "target_hz": 60})
    assert res["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
