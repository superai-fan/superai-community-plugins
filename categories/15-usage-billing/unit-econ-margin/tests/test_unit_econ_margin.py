"""Unit tests for unit-econ-margin."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_task_cogs,
    evaluate_plan_margins,
    handle_tool_call,
    run_margin_sensitivity,
    solve_breakeven_pricing,
)
from src.unit_econ_margin import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-unit-econ-margin"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "calculate_task_cogs",
        "evaluate_plan_margins",
        "run_margin_sensitivity",
        "solve_breakeven_pricing",
    }


def test_calculate_task_cogs_all_components():
    res = calculate_task_cogs(
        prompt_tokens_per_task=2000,
        completion_tokens_per_task=500,
        input_cost_per_1m=3.0,
        output_cost_per_1m=15.0,
        embedding_tokens_per_task=1000,
        embedding_cost_per_1m=0.1,
        tool_calls_per_task=2,
        cost_per_tool_call_usd=0.002,
        cache_hit_ratio=0.5,
        cache_discount_rate=0.5,
        retry_multiplier=1.1,
        infra_overhead_per_task_usd=0.001,
        tasks_per_user_month=200,
    )
    assert res["cogs_per_task_usd"] > 0.015
    assert res["monthly_user_cogs_usd"] == pytest.approx(res["cogs_per_task_usd"] * 200, abs=0.01)
    assert sum(res["component_share_pct"].values()) == pytest.approx(100.0, abs=0.1)


def test_evaluate_plan_margins_detects_power_user_risk():
    plans = [
        {"name": "free", "monthly_price_usd": 0, "avg_tasks_per_month": 20, "users": 500},
        {"name": "starter", "monthly_price_usd": 19, "avg_tasks_per_month": 200, "p95_tasks_per_month": 1500, "users": 100},
        {"name": "team", "monthly_price_usd": 99, "avg_tasks_per_month": 500, "p95_tasks_per_month": 1000, "users": 20},
    ]
    res = evaluate_plan_margins(plans, cogs_per_task_usd=0.02, target_margin_pct=70.0)
    by_name = {p["plan"]: p for p in res["plans"]}
    assert by_name["free"]["health"] == "free_acquisition_cost"
    assert by_name["starter"]["power_user_underwater"] is True
    assert by_name["team"]["health"] == "healthy"
    assert res["total_mrr_usd"] == pytest.approx(3880.0)


def test_run_margin_sensitivity_grid():
    res = run_margin_sensitivity(plan_price_usd=29.0, base_monthly_ai_cogs_usd=5.0, fixed_non_ai_cogs_usd=1.0, target_margin_pct=70.0)
    assert res["total_scenarios"] == 25
    assert 0 < res["safe_scenarios"] < 25
    assert res["grid"][0]["cells"][0]["meets_target"] is True


def test_solve_breakeven_pricing_and_payback():
    res = solve_breakeven_pricing(
        monthly_user_cogs_usd=6.0,
        target_margin_pct=70.0,
        payment_fee_pct=2.9,
        fixed_fee_per_user_usd=0.3,
        cac_usd=45.0,
        monthly_churn_rate=0.05,
        cogs_per_task_usd=0.02,
    )
    assert res["recommended_price_for_target_margin_usd"] > res["breakeven_price_usd"]
    assert res["cac_payback_months"] is not None
    assert res["ltv_to_cac_ratio"] > 3.0
    assert res["safe_monthly_task_cap"] == 300


def test_dispatch_and_zero_cogs():
    res = handle_tool_call(
        "calculate_task_cogs",
        {
            "prompt_tokens_per_task": 0,
            "completion_tokens_per_task": 0,
            "input_cost_per_1m": 3.0,
            "output_cost_per_1m": 15.0,
        },
    )
    assert res["cogs_per_task_usd"] == 0.0
    assert res["component_share_pct"] == {}


def test_negative_margin_plan_flag():
    res = evaluate_plan_margins(
        [{"name": "loss_leader", "monthly_price_usd": 5, "avg_tasks_per_month": 500, "users": 10}],
        cogs_per_task_usd=0.02,
    )
    assert res["plans"][0]["health"] == "negative_margin"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        evaluate_plan_margins([], 0.01)
    with pytest.raises(ValueError):
        solve_breakeven_pricing(5.0, target_margin_pct=90.0, payment_fee_pct=15.0)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
