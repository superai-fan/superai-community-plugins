"""Unit tests for edge-rate-limiter."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_sync_strategies,
    compute_overshoot_bounds,
    handle_tool_call,
    main,
    plan_quota_allocation,
    simulate_multi_pop_limiter,
)


def test_simulate_central_has_zero_overshoot() -> None:
    res = simulate_multi_pop_limiter(limit_per_window=80, strategy="central", total_windows=2)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["total_overshoot"] == 0
    assert res["overshoot_pct"] == 0.0
    assert res["max_window_allowed"] <= 80


def test_simulate_gossip_exhibits_overshoot_on_slow_sync() -> None:
    pops = [
        {"id": "us", "load_per_tick": 15, "rtt_ms": 30},
        {"id": "eu", "load_per_tick": 15, "rtt_ms": 90},
        {"id": "ap", "load_per_tick": 15, "rtt_ms": 140},
    ]
    res = simulate_multi_pop_limiter(
        limit_per_window=100,
        pops=pops,
        strategy="gossip",
        window_ms=1000,
        tick_ms=100,
        sync_interval_ms=500,
        total_windows=2,
    )
    assert res["total_overshoot"] > 0
    assert res["avg_added_latency_ms"] == 2.0


def test_simulate_spike_tick_increases_rejected() -> None:
    pops = [{"id": "edge-1", "load_per_tick": 10, "rtt_ms": 20, "spike_ticks": [1], "spike_multiplier": 5.0}]
    res = simulate_multi_pop_limiter(limit_per_window=50, pops=pops, strategy="central", total_windows=1)
    assert res["total_offered"] == 140
    assert res["total_allowed"] == 50
    assert res["total_rejected"] == 90


def test_compare_sync_strategies_returns_all_four() -> None:
    res = compare_sync_strategies(limit_per_window=90, sync_interval_ms=300, max_overshoot_pct=15.0, max_avg_latency_ms=25.0)
    assert len(res["rankings"]) == 4
    assert res["recommended_strategy"] in {"central", "gossip", "local_burst", "hybrid"}
    strategies = {r["strategy"] for r in res["rankings"]}
    assert strategies == {"central", "gossip", "local_burst", "hybrid"}


def test_compute_overshoot_bounds_scales_with_pops() -> None:
    small = compute_overshoot_bounds(pop_count=2, limit_per_window=1000, window_ms=1000, sync_interval_ms=100)
    large = compute_overshoot_bounds(pop_count=6, limit_per_window=1000, window_ms=1000, sync_interval_ms=400, max_skew_ms=100)
    assert small["bounds"]["central_extra_calls"] == 0
    assert large["bounds"]["gossip_max_extra_calls"] > small["bounds"]["gossip_max_extra_calls"]
    assert large["risk_level"] == "critical"


def test_plan_quota_allocation_weighted_and_reserved() -> None:
    pops = [{"id": "a", "weight": 3}, {"id": "b", "weight": 1}]
    res = plan_quota_allocation(global_limit=1000, pops=pops, mode="headroom_reserved", reserve_ratio=0.2)
    assert res["shared_reserve_pool"] == 200
    assert res["distributed_quota"] == 800
    assert res["allocations"][0]["base_quota"] == 600
    assert res["allocations"][1]["base_quota"] == 200


def test_plan_quota_allocation_starvation_flag() -> None:
    pops = [{"id": "a", "weight": 100}, {"id": "b", "weight": 0.1}]
    res = plan_quota_allocation(global_limit=10, pops=pops, mode="weighted")
    assert "b" in res["starvation_risk_pops"]


def test_error_handling_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        simulate_multi_pop_limiter(limit_per_window=0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})

    out = handle_tool_call(
        "compute_overshoot_bounds",
        {"pop_count": 3, "limit_per_window": 500, "window_ms": 1000, "sync_interval_ms": 200},
    )
    assert out["pop_count"] == 3

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
