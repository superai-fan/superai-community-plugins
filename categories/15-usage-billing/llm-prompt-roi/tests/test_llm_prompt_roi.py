"""Unit tests for llm-prompt-roi."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_prompt_roi,
    handle_tool_call,
    project_monthly_cashflow,
    rank_optimization_backlog,
    sensitivity_matrix,
)
from src.llm_prompt_roi import main

BASE_PARAMS = {
    "monthly_requests": 1_000_000,
    "avg_input_tokens": 2000,
    "avg_output_tokens": 300,
    "input_price_per_1m": 3.0,
    "output_price_per_1m": 15.0,
}


def test_calculate_prompt_roi_ship_immediately() -> None:
    res = calculate_prompt_roi(
        **BASE_PARAMS,
        input_reduction_pct=40.0,
        quality_regression_pct=2.0,
        engineering_hours=16.0,
        hourly_rate_usd=120.0,
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["engineering_cost_usd"] == pytest.approx(1920.0)
    assert res["month_1"]["baseline_spend_usd"] == pytest.approx(10500.0)
    assert res["month_1"]["gross_savings_usd"] == pytest.approx(2400.0)
    assert res["month_1"]["net_savings_usd"] == pytest.approx(2190.0)
    assert res["payback_days"] is not None and res["payback_days"] < 30.0
    assert res["verdict"] == "ship_immediately"


def test_calculate_prompt_roi_negative_net_case() -> None:
    res = calculate_prompt_roi(
        monthly_requests=1000,
        avg_input_tokens=500,
        avg_output_tokens=100,
        input_price_per_1m=1.0,
        output_price_per_1m=2.0,
        input_reduction_pct=10.0,
        engineering_hours=40.0,
        hourly_rate_usd=150.0,
    )
    assert res["payback_days"] is None
    assert res["verdict"] == "do_not_prioritize"
    assert res["horizon_net_profit_usd"] < 0.0


def test_calculate_prompt_roi_zero_effort_instant_payback() -> None:
    res = calculate_prompt_roi(
        **BASE_PARAMS,
        input_reduction_pct=20.0,
        engineering_hours=0.0,
    )
    assert res["payback_days"] == 0.0
    assert res["roi_pct"] is None


def test_project_monthly_cashflow_breakeven_and_growth() -> None:
    res = project_monthly_cashflow(
        **BASE_PARAMS,
        input_reduction_pct=30.0,
        engineering_hours=30.0,
        hourly_rate_usd=120.0,
        horizon_months=6,
        monthly_growth_pct=10.0,
    )
    assert len(res["schedule"]) == 6
    assert res["breakeven_month"] == 3
    assert res["schedule"][-1]["projected_requests"] > res["schedule"][0]["projected_requests"]


def test_sensitivity_matrix_bounds() -> None:
    res = sensitivity_matrix(
        **BASE_PARAMS,
        reduction_pcts=[10.0, 40.0],
        growth_pcts=[0.0, 10.0],
    )
    assert res["scenario_count"] == 4
    assert res["best_case"]["input_reduction_pct"] == 40.0
    assert res["best_case"]["monthly_growth_pct"] == 10.0
    assert res["best_case"]["horizon_net_profit_usd"] > res["worst_case"]["horizon_net_profit_usd"]


def test_rank_optimization_backlog_orders_by_payback() -> None:
    res = rank_optimization_backlog(
        [
            {**BASE_PARAMS, "name": "slow-big", "input_reduction_pct": 15.0, "engineering_hours": 100.0},
            {**BASE_PARAMS, "name": "fast-win", "input_reduction_pct": 45.0, "engineering_hours": 8.0},
        ]
    )
    assert res["initiative_count"] == 2
    assert res["ranked"][0]["name"] == "fast-win"
    assert res["ranked"][0]["priority_rank"] == 1


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="between 0.0 and 99.0"):
        calculate_prompt_roi(**BASE_PARAMS, input_reduction_pct=120.0)
    with pytest.raises(ValueError, match="non-empty"):
        sensitivity_matrix(**BASE_PARAMS, reduction_pcts=[])
    with pytest.raises(ValueError, match="non-empty"):
        sensitivity_matrix(**BASE_PARAMS, growth_pcts=[])
    with pytest.raises(ValueError, match="non-empty"):
        rank_optimization_backlog([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("calculate_prompt_roi", {**BASE_PARAMS, "input_reduction_pct": 25.0})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
