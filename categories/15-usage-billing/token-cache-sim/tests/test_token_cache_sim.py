"""Unit tests for token-cache-sim."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_ttl_policies,
    handle_tool_call,
    simulate_burst_pattern,
    simulate_cache_ttl,
    solve_breakeven_hits,
)
from src.token_cache_sim import main


def _sample_events() -> list[dict]:
    return [
        {"ts_seconds": 0, "prefix_key": "sys", "prefix_tokens": 4096, "suffix_tokens": 200},
        {"ts_seconds": 60, "prefix_key": "sys", "prefix_tokens": 4096, "suffix_tokens": 200},
        {"ts_seconds": 120, "prefix_key": "sys", "prefix_tokens": 4096, "suffix_tokens": 200},
        {"ts_seconds": 600, "prefix_key": "sys", "prefix_tokens": 4096, "suffix_tokens": 200},
        {"ts_seconds": 630, "prefix_key": "sys", "prefix_tokens": 4096, "suffix_tokens": 200},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-token-cache-sim"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_cache_ttl",
        "compare_ttl_policies",
        "solve_breakeven_hits",
        "simulate_burst_pattern",
    }


def test_simulate_cache_ttl_5m_vs_1h():
    short_ttl = simulate_cache_ttl(_sample_events(), ttl_seconds=300, write_multiplier=1.25, read_multiplier=0.1)
    long_ttl = simulate_cache_ttl(_sample_events(), ttl_seconds=3600, write_multiplier=2.0, read_multiplier=0.1)
    assert short_ttl["cache_misses_writes"] == 2
    assert short_ttl["cache_hits"] == 3
    assert long_ttl["cache_misses_writes"] == 1
    assert long_ttl["cache_hits"] == 4
    assert short_ttl["net_savings_usd"] > 0


def test_fixed_vs_sliding_ttl():
    events = [
        {"ts_seconds": 0, "prefix_key": "a", "prefix_tokens": 2048, "suffix_tokens": 100},
        {"ts_seconds": 250, "prefix_key": "a", "prefix_tokens": 2048, "suffix_tokens": 100},
        {"ts_seconds": 400, "prefix_key": "a", "prefix_tokens": 2048, "suffix_tokens": 100},
    ]
    sliding = simulate_cache_ttl(events, ttl_seconds=300, refresh_on_hit=True)
    fixed = simulate_cache_ttl(events, ttl_seconds=300, refresh_on_hit=False)
    assert sliding["cache_hits"] == 2
    assert fixed["cache_hits"] == 1


def test_bypass_below_min_cacheable_tokens():
    events = [{"ts_seconds": 0, "prefix_key": "tiny", "prefix_tokens": 256, "suffix_tokens": 50}]
    res = simulate_cache_ttl(events, min_cacheable_tokens=1024)
    assert res["bypassed_below_min_tokens"] == 1
    assert res["net_savings_usd"] == 0.0


def test_compare_ttl_policies_picks_best():
    comp = compare_ttl_policies(_sample_events(), input_cost_per_1m=3.0)
    assert comp["recommended_policy"] in {"ttl_5m", "ttl_1h"}
    assert len(comp["policies"]) == 2


def test_solve_breakeven_hits():
    p5 = solve_breakeven_hits(write_multiplier=1.25, read_multiplier=0.10)
    p1h = solve_breakeven_hits(write_multiplier=2.0, read_multiplier=0.10)
    assert p5["min_integer_hits_to_profit"] == 1
    assert p1h["min_integer_hits_to_profit"] == 2


def test_simulate_burst_pattern_and_dispatch():
    res = handle_tool_call(
        "simulate_burst_pattern",
        {"bursts": 3, "requests_per_burst": 5, "idle_gap_seconds": 1200},
    )
    assert res["synthetic_requests"] == 15
    assert res["comparison"]["recommended_policy"] != "no_cache"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        simulate_cache_ttl([])
    with pytest.raises(ValueError):
        simulate_cache_ttl(_sample_events(), write_multiplier=0.5)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
