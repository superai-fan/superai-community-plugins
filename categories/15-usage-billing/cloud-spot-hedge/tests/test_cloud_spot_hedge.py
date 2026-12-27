"""Unit tests for cloud-spot-hedge."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_checkpoint_intervals,
    handle_tool_call,
    model_effective_spot_cost,
    optimize_hedge_mix,
    solve_breakeven_preemption,
)
from src.cloud_spot_hedge import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-cloud-spot-hedge"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "model_effective_spot_cost",
        "optimize_hedge_mix",
        "compare_checkpoint_intervals",
        "solve_breakeven_preemption",
    }


def test_model_effective_spot_cost_viable():
    res = model_effective_spot_cost(spot_hourly_usd=1.2, on_demand_hourly_usd=3.2, preemptions_per_hour=0.1)
    assert res["prefer_on_demand_fallback"] is False
    assert res["effective_spot_hourly_usd"] > 1.2
    assert res["savings_vs_on_demand_pct"] > 50.0


def test_model_extreme_preemption_triggers_fallback():
    res = model_effective_spot_cost(spot_hourly_usd=1.5, on_demand_hourly_usd=2.0, preemptions_per_hour=5.0)
    assert res["prefer_on_demand_fallback"] is True


def test_optimize_hedge_mix_respects_floor():
    res = optimize_hedge_mix(spot_hourly_usd=1.0, on_demand_hourly_usd=3.0, preemptions_per_hour=0.1, min_on_demand_share=0.25, fleet_size=10)
    assert res["recommended_on_demand_share"] == pytest.approx(0.25)
    assert res["recommended_spot_share"] == pytest.approx(0.75)
    assert res["monthly_savings_usd"] > 0


def test_optimize_hedge_falls_back_to_all_on_demand():
    res = optimize_hedge_mix(spot_hourly_usd=2.9, on_demand_hourly_usd=3.0, preemptions_per_hour=2.0)
    assert res["recommended_on_demand_share"] == 1.0


def test_compare_checkpoint_intervals():
    res = compare_checkpoint_intervals(1.0, 3.0, preemptions_per_hour=0.5, intervals_minutes=[2, 10, 30, 60])
    assert res["optimal_interval_minutes"] in {10.0, 30.0}
    assert len(res["intervals"]) == 4


def test_solve_breakeven_preemption_and_dispatch():
    res = handle_tool_call(
        "solve_breakeven_preemption",
        {"spot_hourly_usd": 1.0, "on_demand_hourly_usd": 3.0},
    )
    assert res["viable_at_zero_preemption"] is True
    assert res["max_preemptions_per_hour"] > 2.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        model_effective_spot_cost(1.0, 0.0)
    with pytest.raises(ValueError):
        optimize_hedge_mix(1.0, 3.0, min_on_demand_share=1.5)
    with pytest.raises(ValueError):
        compare_checkpoint_intervals(1.0, 3.0, 0.1, intervals_minutes=[])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
