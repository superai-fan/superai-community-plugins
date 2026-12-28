"""Unit tests for quota-tier-planner."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_capacity_plan,
    estimate_batch_savings,
    handle_tool_call,
    optimize_tier_mix,
    simulate_quota_queue,
)
from src.quota_tier_planner import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-quota-tier-planner"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_quota_queue",
        "optimize_tier_mix",
        "estimate_batch_savings",
        "build_capacity_plan",
    }


def test_simulate_queue_rpm_bottleneck_and_wait():
    res = simulate_quota_queue(
        minute_requests=[120, 80, 20, 10, 10],
        avg_tokens_per_request=500,
        rpm_limit=60,
        tpm_limit=100_000,
        max_queue_wait_minutes=3,
    )
    assert res["limiting_dimension"] == "rpm"
    assert res["effective_rpm_cap"] == 60.0
    assert res["throttled_minutes"] >= 2
    assert res["peak_queue_depth"] >= 60.0
    assert res["total_served_requests"] == pytest.approx(240.0)
    assert res["dropped_timeout_requests"] == 0.0


def test_simulate_queue_tpm_bottleneck_and_rpd_exhaustion():
    res = simulate_quota_queue(
        minute_requests=[50, 50, 50, 50],
        avg_tokens_per_request=5_000,
        rpm_limit=100,
        tpm_limit=100_000,
        rpd_limit=55,
    )
    assert res["limiting_dimension"] == "tpm"
    assert res["effective_rpm_cap"] == 20.0
    assert res["total_served_requests"] == pytest.approx(55.0)
    assert res["rpd_exhausted_at_minute"] == 2
    assert res["dropped_rpd_requests"] > 0


def test_simulate_queue_timeout_drops():
    res = simulate_quota_queue(
        minute_requests=[200, 0, 0, 0, 0],
        avg_tokens_per_request=100,
        rpm_limit=50,
        tpm_limit=100_000,
        max_queue_wait_minutes=1,
    )
    assert res["dropped_timeout_requests"] == pytest.approx(100.0)
    assert res["drop_rate"] == pytest.approx(0.5)


def test_optimize_tier_mix_constraints_and_hybrid():
    res = optimize_tier_mix(
        peak_rpm=300,
        peak_tpm=500_000,
        daily_requests=50_000,
        avg_input_tokens=800,
        avg_output_tokens=200,
        headroom_factor=1.2,
        min_quality_score=0.9,
        max_p95_latency_ms=1300,
    )
    by_name = {t["name"]: t for t in res["tiers_evaluated"]}
    assert res["recommended_tier"] == "tier_3_scale"
    assert by_name["tier_3_scale"]["monthly_cost_usd"] < by_name["tier_2_growth"]["monthly_cost_usd"]
    assert res["recommended_monthly_cost_usd"] == by_name["tier_3_scale"]["monthly_cost_usd"]
    assert len(res["tiers_evaluated"]) == 4

    low_vol = optimize_tier_mix(
        peak_rpm=300,
        peak_tpm=500_000,
        daily_requests=5_000,
        avg_input_tokens=800,
        avg_output_tokens=200,
        headroom_factor=1.2,
        min_quality_score=0.9,
        max_p95_latency_ms=1300,
    )
    assert low_vol["recommended_tier"] == "tier_2_growth"


def test_estimate_batch_savings_with_cache():
    res = estimate_batch_savings(
        monthly_requests=100_000,
        avg_input_tokens=1_000,
        avg_output_tokens=500,
        deferrable_ratio=0.5,
        input_cost_per_1m=2.0,
        output_cost_per_1m=8.0,
        batch_discount_rate=0.5,
        prompt_cache_hit_ratio=0.4,
        cache_discount_rate=0.5,
    )
    assert res["baseline_monthly_cost_usd"] == pytest.approx(600.0)
    assert res["monthly_savings_usd"] > 150.0
    assert res["annual_savings_usd"] == pytest.approx(res["monthly_savings_usd"] * 12.0, abs=0.2)
    assert res["batch_requests"] == pytest.approx(50_000.0)


def test_build_capacity_plan_via_dispatch():
    plan = handle_tool_call(
        "build_capacity_plan",
        {
            "minute_requests": [40, 80, 120, 60],
            "avg_input_tokens": 600,
            "avg_output_tokens": 200,
            "deferrable_ratio": 0.4,
        },
    )
    assert plan["tier_selection"]["recommended_tier"] is not None
    assert plan["queue_simulation"]["total_incoming_requests"] == pytest.approx(300.0)
    assert plan["batch_savings"]["savings_pct"] > 0


def test_error_handling_and_cli(capsys):
    with pytest.raises(ValueError):
        simulate_quota_queue([], 100, 10, 1000)
    with pytest.raises(ValueError):
        estimate_batch_savings(100, 100, 100, 1.5, 1.0, 2.0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})

    assert main(["--list-tools"]) == 0
    out = capsys.readouterr().out
    assert "optimize_tier_mix" in out
