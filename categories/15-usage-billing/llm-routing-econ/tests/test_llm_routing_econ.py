"""Unit tests for llm-routing-econ."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_routing_topologies,
    evaluate_cascade_cost,
    find_min_acceptance_rate,
    handle_tool_call,
    sweep_confidence_thresholds,
)
from src.llm_routing_econ import main

TWO_TIERS = [
    {"name": "flash", "cost_per_call_usd": 0.002, "accept_rate_pct": 70.0, "latency_ms": 200.0},
    {"name": "flagship", "cost_per_call_usd": 0.03, "accept_rate_pct": 100.0, "latency_ms": 1400.0},
]


def test_evaluate_cascade_cost_saves_vs_flagship() -> None:
    res = evaluate_cascade_cost(monthly_requests=100_000, tiers=TWO_TIERS)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["baseline_flagship_monthly_usd"] == pytest.approx(3000.0)
    assert res["cascade_monthly_usd"] == pytest.approx(1100.0)
    assert res["double_pay_escalation_waste_usd"] == pytest.approx(60.0)
    assert res["profitable"] is True


def test_evaluate_cascade_unprofitable_when_low_accept() -> None:
    res = evaluate_cascade_cost(
        monthly_requests=10_000,
        tiers=[
            {"name": "mid", "cost_per_call_usd": 0.02, "accept_rate_pct": 20.0, "latency_ms": 600.0},
            {"name": "flagship", "cost_per_call_usd": 0.03, "accept_rate_pct": 100.0, "latency_ms": 1200.0},
        ],
    )
    assert res["profitable"] is False
    assert res["monthly_savings_usd"] < 0.0


def test_find_min_acceptance_rate_exact() -> None:
    res = find_min_acceptance_rate(cheap_cost_per_call_usd=0.003, flagship_cost_per_call_usd=0.03, router_cost_per_call_usd=0.003)
    assert res["feasible"] is True
    assert res["breakeven_accept_rate_pct"] == pytest.approx(20.0)


def test_find_min_acceptance_infeasible() -> None:
    res = find_min_acceptance_rate(cheap_cost_per_call_usd=0.025, flagship_cost_per_call_usd=0.02)
    assert res["feasible"] is False
    assert res["breakeven_accept_rate_pct"] is None


def test_sweep_confidence_thresholds_monotonic() -> None:
    res = sweep_confidence_thresholds(monthly_requests=10_000, cheap_cost_per_call_usd=0.002, flagship_cost_per_call_usd=0.02, accept_rates_pct=[30.0, 60.0, 90.0])
    assert res["points_tested"] == 3
    savings = [r["monthly_savings_usd"] for r in res["curve"]]
    assert savings[0] < savings[1] < savings[2]


def test_compare_routing_topologies_picks_three_tier() -> None:
    res = compare_routing_topologies(monthly_requests=100_000)
    assert len(res["topologies"]) == 3
    assert res["recommended_topology"] == "three_tier_cascade"


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        evaluate_cascade_cost(monthly_requests=1000, tiers=[])
    with pytest.raises(ValueError, match="Duplicate"):
        evaluate_cascade_cost(monthly_requests=1000, tiers=[TWO_TIERS[0], TWO_TIERS[0]])
    with pytest.raises(ValueError, match="non-empty"):
        sweep_confidence_thresholds(1000, 0.001, 0.01, accept_rates_pct=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("find_min_acceptance_rate", {"cheap_cost_per_call_usd": 0.002, "flagship_cost_per_call_usd": 0.02})
    assert out["breakeven_accept_rate_pct"] == pytest.approx(10.0)
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
