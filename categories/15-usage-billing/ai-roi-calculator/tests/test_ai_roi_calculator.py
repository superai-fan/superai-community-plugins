"""Unit tests for ai-roi-calculator."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_ai_initiatives,
    compute_ai_roi,
    handle_tool_call,
    run_roi_sensitivity,
    solve_breakeven_adoption,
)
from src.ai_roi_calculator import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ai-roi-calculator"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_ai_roi",
        "run_roi_sensitivity",
        "compare_ai_initiatives",
        "solve_breakeven_adoption",
    }


def test_compute_ai_roi_profitable_case():
    res = compute_ai_roi(
        users=100,
        hours_saved_per_user_month=4,
        blended_hourly_rate_usd=60,
        build_cost_usd=40_000,
        monthly_inference_cost_usd=2_500,
        monthly_maintenance_usd=1_500,
        adoption_rate=0.8,
        ramp_months=3,
        horizon_months=12,
    )
    assert res["net_profit_usd"] > 50_000
    assert res["roi_pct"] > 50.0
    assert res["npv_usd"] > 0
    assert 3 <= res["payback_month"] <= 8


def test_compute_ai_roi_negative_case():
    res = compute_ai_roi(users=5, hours_saved_per_user_month=1, blended_hourly_rate_usd=50, build_cost_usd=100_000, horizon_months=12)
    assert res["net_profit_usd"] < 0
    assert res["payback_month"] is None


def test_run_roi_sensitivity_grid():
    res = run_roi_sensitivity(users=80, hours_saved_per_user_month=3, blended_hourly_rate_usd=55, build_cost_usd=40_000, monthly_inference_cost_usd=1000)
    assert res["total_scenarios"] == 16
    assert 0 < res["positive_npv_scenarios"] <= 16


def test_compare_ai_initiatives_respects_budget():
    inits = [
        {"name": "huge", "users": 200, "hours_saved_per_user_month": 5, "blended_hourly_rate_usd": 60, "build_cost_usd": 120_000},
        {"name": "focused", "users": 100, "hours_saved_per_user_month": 4, "blended_hourly_rate_usd": 60, "build_cost_usd": 30_000},
    ]
    res = compare_ai_initiatives(inits, build_budget_usd=50_000)
    assert res["top_pick"] == "focused"


def test_solve_breakeven_adoption_and_dispatch():
    res = handle_tool_call(
        "solve_breakeven_adoption",
        {
            "users": 100,
            "hours_saved_per_user_month": 5,
            "blended_hourly_rate_usd": 50,
            "build_cost_usd": 60_000,
            "monthly_inference_cost_usd": 2_000,
            "horizon_months": 12,
        },
    )
    assert res["feasible"] is True
    assert res["breakeven_adoption_pct"] == pytest.approx(28.0)


def test_zero_build_cost_instant_payback():
    res = compute_ai_roi(users=10, hours_saved_per_user_month=2, blended_hourly_rate_usd=50, build_cost_usd=0)
    assert res["payback_month"] == 0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        compute_ai_roi(0, 2, 50, 1000)
    with pytest.raises(ValueError):
        compare_ai_initiatives([])
    with pytest.raises(ValueError):
        solve_breakeven_adoption(10, 0, 50, 1000)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
