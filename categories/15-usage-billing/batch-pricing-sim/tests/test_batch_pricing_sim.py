"""Unit tests for batch-pricing-sim."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_sla_tradeoff_matrix,
    compare_pricing_modes,
    handle_tool_call,
    simulate_hourly_offpeak,
    solve_breakeven_split,
)
from src.batch_pricing_sim import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-batch-pricing-sim"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "compare_pricing_modes",
        "build_sla_tradeoff_matrix",
        "solve_breakeven_split",
        "simulate_hourly_offpeak",
    }


def test_compare_pricing_modes_ranking():
    res = compare_pricing_modes(
        monthly_requests=100_000,
        avg_input_tokens=1_000,
        avg_output_tokens=500,
        input_cost_per_1m=3.0,
        output_cost_per_1m=15.0,
        cache_hit_ratio=0.5,
        cache_read_multiplier=0.1,
    )
    assert res["baseline_monthly_cost_usd"] == pytest.approx(1050.0)
    assert res["cheapest_mode"] == "batch_cached"
    assert res["max_savings_pct"] > 50.0
    assert len(res["modes"]) == 5


def test_build_sla_tradeoff_matrix():
    workloads = [
        {"name": "chat_ui", "monthly_requests": 50_000, "avg_input_tokens": 800, "avg_output_tokens": 200, "max_turnaround_hours": 0.1},
        {"name": "nightly_eval", "monthly_requests": 50_000, "avg_input_tokens": 1_500, "avg_output_tokens": 500, "max_turnaround_hours": 24.0},
        {"name": "report_gen", "monthly_requests": 20_000, "avg_input_tokens": 1_000, "avg_output_tokens": 500, "max_turnaround_hours": 8.0},
    ]
    res = build_sla_tradeoff_matrix(workloads, input_cost_per_1m=2.0, output_cost_per_1m=8.0, cache_hit_ratio=0.4)
    by_name = {row["workload"]: row for row in res["matrix"]}
    assert by_name["chat_ui"]["recommended_mode"] == "realtime_cached"
    assert by_name["nightly_eval"]["recommended_mode"] == "batch_cached"
    assert by_name["report_gen"]["recommended_mode"] == "off_peak"
    assert res["total_monthly_savings_usd"] > 0


def test_solve_breakeven_split_with_budget():
    res = solve_breakeven_split(
        monthly_requests=100_000,
        avg_input_tokens=1_000,
        avg_output_tokens=500,
        input_cost_per_1m=2.0,
        output_cost_per_1m=8.0,
        max_avg_turnaround_hours=12.0,
        monthly_budget_usd=480.0,
        batch_discount_rate=0.5,
        step_pct=10,
    )
    assert res["optimal_sla_split"] is not None
    assert res["optimal_sla_split"]["batch_share_pct"] == 40
    assert res["optimal_sla_split"]["monthly_cost_usd"] == pytest.approx(480.0)
    assert res["budget_feasible_with_sla"] is True
    assert res["min_batch_share_for_budget"] is not None


def test_solve_breakeven_infeasible_budget():
    res = solve_breakeven_split(
        monthly_requests=100_000,
        avg_input_tokens=1_000,
        avg_output_tokens=500,
        input_cost_per_1m=2.0,
        output_cost_per_1m=8.0,
        max_avg_turnaround_hours=2.0,
        monthly_budget_usd=100.0,
    )
    assert res["budget_feasible_with_sla"] is False


def test_simulate_hourly_offpeak_and_dispatch():
    hourly = [100] * 7 + [500] * 15 + [150] * 2
    res = handle_tool_call(
        "simulate_hourly_offpeak",
        {
            "hourly_requests": hourly,
            "avg_input_tokens": 1_000,
            "avg_output_tokens": 500,
            "input_cost_per_1m": 3.0,
            "output_cost_per_1m": 15.0,
            "deferrable_peak_ratio": 0.5,
        },
    )
    assert res["daily_total_requests"] == pytest.approx(8500.0)
    assert res["daily_shifted_to_offpeak_requests"] == pytest.approx(3750.0)
    assert res["monthly_savings_usd"] > 0
    assert res["off_peak_share_pct"] > 50.0


def test_zero_volume_edge_case():
    res = compare_pricing_modes(0, 1000, 500, 3.0, 15.0)
    assert res["baseline_monthly_cost_usd"] == 0.0
    assert res["max_savings_pct"] == 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        build_sla_tradeoff_matrix([], 1.0, 2.0)
    with pytest.raises(ValueError):
        simulate_hourly_offpeak([10] * 12, 100, 100, 1.0, 2.0)
    with pytest.raises(ValueError):
        compare_pricing_modes(100, 100, 100, 1.0, 2.0, cache_hit_ratio=1.5)
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})

    assert main(["--list-tools"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["plugin_id"] == PLUGIN_ID
