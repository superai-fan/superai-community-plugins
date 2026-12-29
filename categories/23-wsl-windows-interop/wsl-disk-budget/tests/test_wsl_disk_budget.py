"""Unit tests for wsl-disk-budget."""

from __future__ import annotations

import json
import pytest

from src.wsl_disk_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_cleanup_plan,
    check_disk_budget,
    classify_disk_usage,
    estimate_vhdx_compaction,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-disk-budget"
    assert {t["name"] for t in TOOL_SPEC} == {
        "classify_disk_usage",
        "estimate_vhdx_compaction",
        "build_cleanup_plan",
        "check_disk_budget",
    }


def test_classify_disk_usage_categories() -> None:
    dirs = [
        {"path": "/opt/user/.cache/pip", "size_gb": 2.0},
        {"path": "/tmp/scratch", "size_gb": 1.0},
        {"path": "/srv/app/node_modules", "size_gb": 4.0},
        {"path": "/var/lib/docker/overlay2", "size_gb": 6.0},
        {"path": "/srv/data/postgres", "size_gb": 10.0},
    ]
    res = classify_disk_usage(dirs)
    assert res["total_gb"] == 23.0
    assert res["reclaimable_safe_gb"] == 3.0
    assert res["reclaimable_review_gb"] == 10.0
    assert res["totals_by_category"]["protected_data"] == 10.0


def test_estimate_vhdx_compaction() -> None:
    worth = estimate_vhdx_compaction(vhdx_allocated_gb=80, fs_used_gb=42, planned_reclaim_gb=10)
    assert worth["projected_used_gb"] == 32.0
    assert worth["projected_compact_reclaim_gb"] == 48.0
    assert worth["worth_compacting"] is True

    modest = estimate_vhdx_compaction(vhdx_allocated_gb=20, fs_used_gb=18, planned_reclaim_gb=1)
    assert modest["worth_compacting"] is False


def test_build_cleanup_plan_prioritizes_safe_first() -> None:
    dirs = [
        {"path": "/srv/app/node_modules", "size_gb": 5.0},
        {"path": "/opt/dev/.cache/npm-cache", "size_gb": 3.0},
        {"path": "/tmp/old_logs", "size_gb": 2.5},
        {"path": "/srv/repo/src", "size_gb": 12.0},
    ]
    res = build_cleanup_plan(dirs, target_reclaim_gb=5.0, include_review_tier=True)
    assert res["dry_run"] is True
    assert res["goal_met"] is True
    assert res["step_count"] == 2
    assert all(step["safety"] == "safe" for step in res["steps"])


def test_build_cleanup_plan_excludes_review_when_disabled() -> None:
    dirs = [
        {"path": "/srv/app/node_modules", "size_gb": 5.0},
        {"path": "/tmp/cache", "size_gb": 1.0},
    ]
    res = build_cleanup_plan(dirs, target_reclaim_gb=4.0, include_review_tier=False)
    assert res["goal_met"] is False
    assert res["planned_reclaim_gb"] == 1.0


def test_check_disk_budget_states() -> None:
    assert check_disk_budget(20, 100, monthly_growth_gb=2, months=6)["status"] == "healthy"
    assert check_disk_budget(82, 100, monthly_growth_gb=0, months=6)["status"] == "warning"
    breach = check_disk_budget(45, 60, monthly_growth_gb=5, months=4)
    assert breach["status"] == "breach_projected"
    assert breach["months_to_full"] == 3.0
    assert check_disk_budget(70, 60)["status"] == "over_quota"


def test_classify_disk_usage_rejects_negative() -> None:
    with pytest.raises(ValueError):
        classify_disk_usage([{"path": "/tmp/a", "size_gb": -1.0}])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_disk_budget", {"used_gb": 10, "quota_gb": 50})
    assert res["status"] == "healthy"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
