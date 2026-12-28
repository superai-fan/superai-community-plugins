"""Unit tests for offline-cache-lru."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_cache_policies,
    handle_tool_call,
    main,
    profile_access_trace,
    simulate_cache_policy,
    sweep_cache_capacity,
)


def _sample_trace() -> list[dict]:
    keys = ["h1", "h2", "h1", "h2", "s1", "s2", "h1", "h2", "s3", "s4", "h1", "h2", "h1", "h2"]
    return [{"key": k, "bytes": 10} for k in keys]


def test_simulate_lru_basic_hits() -> None:
    res = simulate_cache_policy(_sample_trace(), capacity_bytes=30, policy="lru")
    assert res["plugin_id"] == PLUGIN_ID
    assert res["hits"] > 0
    assert res["hits"] + res["misses"] == len(_sample_trace())
    assert res["final_occupancy_bytes"] <= 30


def test_simulate_lfu_and_s3_fifo_scan_resistance() -> None:
    lfu = simulate_cache_policy(_sample_trace(), capacity_bytes=30, policy="lfu")
    fifo = simulate_cache_policy(_sample_trace(), capacity_bytes=30, policy="fifo")
    s3 = simulate_cache_policy(_sample_trace(), capacity_bytes=30, policy="s3_fifo")
    assert lfu["hits"] >= fifo["hits"]
    assert s3["final_occupancy_bytes"] <= 30


def test_oversized_item_skipped_without_evicting() -> None:
    trace = [{"key": "small", "bytes": 10}, {"key": "huge", "bytes": 999}, {"key": "small", "bytes": 10}]
    res = simulate_cache_policy(trace, capacity_bytes=20, policy="lru")
    assert res["hits"] == 1
    assert res["evictions"] == 0


def test_compare_cache_policies_ranks_all_four() -> None:
    res = compare_cache_policies(_sample_trace(), capacity_bytes=30, optimize_for="hit_rate")
    assert len(res["rankings"]) == 4
    assert res["recommended_policy"] in {"lru", "lfu", "fifo", "s3_fifo"}


def test_sweep_cache_capacity_monotonic() -> None:
    res = sweep_cache_capacity(_sample_trace(), capacities_bytes=[10, 30, 80], policy="lru")
    rates = [pt["hit_rate_pct"] for pt in res["curve"]]
    assert rates[0] <= rates[1] <= rates[2]


def test_profile_access_trace_stats() -> None:
    prof = profile_access_trace(_sample_trace())
    assert prof["unique_keys"] == 6
    assert prof["working_set_bytes"] == 60
    assert prof["one_hit_wonder_pct"] > 50.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        simulate_cache_policy([], capacity_bytes=0)
    with pytest.raises(ValueError):
        simulate_cache_policy([], capacity_bytes=10, policy="random")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("profile_access_trace", {"trace": _sample_trace()})
    assert out["unique_keys"] == 6

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
