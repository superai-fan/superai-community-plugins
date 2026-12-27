"""Unit tests for cloud-commit-opt."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_utilization_profile,
    calculate_commit_breakeven,
    compare_term_options,
    handle_tool_call,
    optimize_commitment_coverage,
)
from src.cloud_commit_opt import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-cloud-commit-opt"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "optimize_commitment_coverage",
        "compare_term_options",
        "calculate_commit_breakeven",
        "analyze_utilization_profile",
    }


def test_optimize_commitment_coverage_steady_load():
    hourly = [10] * 12 + [14] * 12
    res = optimize_commitment_coverage(hourly, on_demand_hourly_usd=2.0, discount_pct=40.0)
    assert res["optimal"]["commit_units"] >= 10.0
    assert res["optimal"]["savings_vs_on_demand_usd"] > 0
    assert res["optimal"]["savings_pct"] > 30.0


def test_optimize_commitment_coverage_respects_waste_cap():
    hourly = [10] * 12 + [2] * 12
    res = optimize_commitment_coverage(hourly, on_demand_hourly_usd=2.0, discount_pct=50.0, max_waste_pct=5.0)
    assert res["optimal"]["idle_waste_pct"] <= 5.0


def test_compare_term_options_ranking():
    hourly = [8] * 16 + [12] * 8
    res = compare_term_options(hourly, on_demand_hourly_usd=3.0)
    by_term = {o["term"]: o for o in res["options"]}
    assert by_term["3_year_commit"]["projected_monthly_usd"] < by_term["1_year_commit"]["projected_monthly_usd"]
    assert by_term["1_year_commit"]["projected_monthly_usd"] < by_term["on_demand"]["projected_monthly_usd"]


def test_calculate_commit_breakeven_with_upfront():
    res = calculate_commit_breakeven(on_demand_hourly_usd=4.0, reserved_hourly_usd=2.0, upfront_usd=2920.0, term_months=12)
    assert res["viable"] is True
    assert res["upfront_payback_months"] == pytest.approx(2.0, abs=0.05)
    assert res["breakeven_utilization_pct"] < 65.0


def test_analyze_utilization_profile_grades():
    steady = analyze_utilization_profile([10, 10, 11, 10, 9, 10])
    bursty = analyze_utilization_profile([0, 0, 0, 0, 1, 20])
    assert steady["commit_readiness"] == "high_commit_ready"
    assert bursty["commit_readiness"] == "bursty_prefer_on_demand"


def test_dispatch_and_zero_demand():
    res = handle_tool_call("optimize_commitment_coverage", {"hourly_units": [0, 0, 0], "on_demand_hourly_usd": 2.0})
    assert res["on_demand_baseline_usd"] == 0.0
    assert res["optimal"]["commit_units"] == 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        optimize_commitment_coverage([], 2.0)
    with pytest.raises(ValueError):
        calculate_commit_breakeven(0, 1.0)
    with pytest.raises(ValueError):
        analyze_utilization_profile([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
