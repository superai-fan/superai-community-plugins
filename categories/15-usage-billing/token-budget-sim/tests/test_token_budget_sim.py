"""Unit tests for token-budget-sim."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_pooled_vs_per_user,
    evaluate_rollover_policy,
    handle_tool_call,
    simulate_token_pool,
    size_pool_for_confidence,
)
from src.token_budget_sim import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-token-budget-sim"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_token_pool",
        "evaluate_rollover_policy",
        "size_pool_for_confidence",
        "compare_pooled_vs_per_user",
    }


def test_simulate_token_pool_deterministic():
    r1 = simulate_token_pool(user_count=30, avg_tokens_per_user=10_000, pool_tokens=320_000, burst_cv=0.7, seed=7)
    r2 = simulate_token_pool(user_count=30, avg_tokens_per_user=10_000, pool_tokens=320_000, burst_cv=0.7, seed=7)
    assert r1 == r2
    assert r1["p99_demand_tokens"] >= r1["p95_demand_tokens"] >= r1["p50_demand_tokens"]


def test_simulate_zero_variance_exact():
    res = simulate_token_pool(user_count=10, avg_tokens_per_user=1000, pool_tokens=10_000, burst_cv=0.0)
    assert res["exhaustion_prob_pct"] == 0.0
    assert res["mean_demand_tokens"] == pytest.approx(10_000.0)


def test_evaluate_rollover_policy():
    res = evaluate_rollover_policy(
        monthly_grant_tokens=1000,
        monthly_demands=[600, 1200, 1500],
        rollover_ratio=0.5,
        max_rollover_multiplier=0.5,
    )
    # Month 1 leftover 400 -> 200 banked, 200 expired. Month 2 avail 1200 -> 0 shortfall. Month 3 avail 1000 -> 500 shortfall.
    assert res["total_expired_tokens"] == pytest.approx(200.0)
    assert res["stockout_months"] == 1
    assert res["total_shortfall_tokens"] == pytest.approx(500.0)


def test_size_pool_for_confidence():
    p90 = size_pool_for_confidence(25, 10_000, burst_cv=0.8, confidence_pct=90.0)
    p99 = size_pool_for_confidence(25, 10_000, burst_cv=0.8, confidence_pct=99.0)
    assert p99["recommended_pool_tokens"] >= p90["recommended_pool_tokens"]


def test_compare_pooled_vs_per_user_and_dispatch():
    res = handle_tool_call(
        "compare_pooled_vs_per_user",
        {"user_count": 40, "avg_tokens_per_user": 10_000, "burst_cv": 0.9, "confidence_pct": 95.0},
    )
    assert res["shared_pool_tokens"] < res["fixed_total_pool_tokens"]
    assert res["multiplexing_savings_pct"] > 20.0


def test_overage_cost_computed():
    res = simulate_token_pool(10, 10_000, pool_tokens=50_000, burst_cv=0.1, overage_cost_per_1m=10.0)
    assert res["exhaustion_prob_pct"] > 90.0
    assert res["expected_overage_cost_usd"] > 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        simulate_token_pool(0, 1000, 5000)
    with pytest.raises(ValueError):
        evaluate_rollover_policy(1000, [])
    with pytest.raises(ValueError):
        compare_pooled_vs_per_user(1, 1000)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
