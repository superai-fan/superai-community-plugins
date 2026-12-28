"""Unit tests for finops-idle-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_idle_savings,
    build_rollout_wave_plan,
    calculate_automation_payback,
    compare_sleep_schedules,
    handle_tool_call,
)
from src.finops_idle_audit import main

SAMPLE_ENVS = [
    {"env_id": "dev-core", "tier": "dev", "monthly_compute_usd": 2000.0, "monthly_storage_usd": 200.0},
    {"env_id": "qa-suite", "tier": "qa", "monthly_compute_usd": 1500.0, "monthly_storage_usd": 100.0},
    {"env_id": "staging-web", "tier": "staging", "monthly_compute_usd": 3000.0, "monthly_storage_usd": 400.0},
    {"env_id": "prod-main", "tier": "prod", "monthly_compute_usd": 8000.0, "monthly_storage_usd": 1500.0, "sleep_eligible": True},
]


def test_audit_idle_savings_protects_prod() -> None:
    res = audit_idle_savings(SAMPLE_ENVS, active_hours_per_weekday=10.0, active_weekdays=5.0)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["summary"]["eligible_count"] == 3
    by_id = {e["env_id"]: e for e in res["environments"]}
    assert by_id["prod-main"]["status"] == "protected_prod"
    assert by_id["prod-main"]["monthly_savings_usd"] == 0.0
    assert by_id["staging-web"]["monthly_savings_usd"] > 1500.0
    assert res["summary"]["annual_savings_usd"] == pytest.approx(res["summary"]["monthly_savings_usd"] * 12.0, abs=0.2)


def test_audit_already_optimized_env() -> None:
    res = audit_idle_savings(
        [{"env_id": "dev-slept", "tier": "dev", "monthly_compute_usd": 500.0, "current_active_hours_per_week": 40.0}],
        active_hours_per_weekday=10.0,
        active_weekdays=5.0,
    )
    assert res["environments"][0]["status"] == "already_optimized"
    assert res["summary"]["monthly_savings_usd"] == 0.0


def test_compare_sleep_schedules_strict_wins() -> None:
    res = compare_sleep_schedules(SAMPLE_ENVS)
    assert res["schedule_count"] == 3
    assert res["best_savings_schedule"] == "strict_9to6"
    assert res["schedules"][0]["annual_savings_usd"] > res["schedules"][-1]["annual_savings_usd"]


def test_calculate_automation_payback_positive_roi() -> None:
    res = calculate_automation_payback(SAMPLE_ENVS, implementation_hours=20.0, hourly_rate_usd=120.0, monthly_maintenance_usd=100.0)
    assert res["upfront_cost_usd"] == pytest.approx(2400.0)
    assert res["payback_days"] is not None and res["payback_days"] < 30.0
    assert res["year_1_roi_pct"] is not None and res["year_1_roi_pct"] > 500.0


def test_calculate_automation_payback_unprofitable() -> None:
    res = calculate_automation_payback(
        [{"env_id": "tiny", "tier": "dev", "monthly_compute_usd": 50.0}],
        implementation_hours=10.0,
        hourly_rate_usd=100.0,
        monthly_maintenance_usd=200.0,
    )
    assert res["payback_days"] is None
    assert res["year_1_net_profit_usd"] < 0.0


def test_build_rollout_wave_plan_separates_tiers() -> None:
    res = build_rollout_wave_plan(SAMPLE_ENVS)
    waves = res["waves"]
    assert {e["env_id"] for e in waves["wave_1_quick_wins"]} == {"dev-core", "qa-suite"}
    assert {e["env_id"] for e in waves["wave_2_staging_review"]} == {"staging-web"}
    assert {e["env_id"] for e in waves["wave_3_excluded_or_prod"]} == {"prod-main"}
    assert res["wave_monthly_savings_usd"]["wave_3_excluded_or_prod"] == 0.0


def test_validation_errors_including_empty_schedules() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_idle_savings([])
    with pytest.raises(ValueError, match="Duplicate"):
        audit_idle_savings([SAMPLE_ENVS[0], SAMPLE_ENVS[0]])
    with pytest.raises(ValueError, match="tier"):
        audit_idle_savings([{"env_id": "x", "tier": "unknown", "monthly_compute_usd": 100.0}])
    with pytest.raises(ValueError, match="non-empty"):
        compare_sleep_schedules(SAMPLE_ENVS, schedules={})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("build_rollout_wave_plan", {"environments": SAMPLE_ENVS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
