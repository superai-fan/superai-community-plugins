"""Unit tests for token-cache-roi."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    cache_sensitivity_grid,
    calculate_cache_breakeven,
    handle_tool_call,
    rank_prompt_endpoints,
    simulate_ttl_economics,
)
from src.token_cache_roi import main


def test_calculate_cache_breakeven_exact_formula() -> None:
    res = calculate_cache_breakeven(
        prefix_tokens=8000,
        input_price_per_1m=3.0,
        write_multiplier=1.25,
        read_multiplier=0.10,
        expected_reuses_per_write=10.0,
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["breakeven_reuses"] == pytest.approx(0.25 / 0.90, abs=1e-3)
    assert res["breakeven_reuses_ceil"] == 1
    assert res["profitable"] is True
    assert res["recommendation"] == "enable_caching"


def test_calculate_cache_breakeven_below_min_tokens() -> None:
    res = calculate_cache_breakeven(prefix_tokens=512, input_price_per_1m=3.0, min_cacheable_tokens=1024)
    assert res["eligible"] is False
    assert res["profitable"] is False
    assert res["recommendation"] == "prefix_below_min_tokens"


def test_simulate_ttl_economics_high_vs_low_rate() -> None:
    busy = simulate_ttl_economics(prefix_tokens=8000, dynamic_input_tokens=500, requests_per_hour=120.0, ttl_mode="sliding")
    quiet = simulate_ttl_economics(prefix_tokens=8000, dynamic_input_tokens=500, requests_per_hour=0.2, ttl_mode="sliding")
    assert busy["cache_hit_rate_pct"] > 99.0
    assert busy["should_enable"] is True
    assert busy["net_monthly_savings_usd"] > 1000.0
    assert quiet["cache_hit_rate_pct"] < 5.0
    assert quiet["should_enable"] is False


def test_simulate_ttl_economics_fixed_mode() -> None:
    fixed = simulate_ttl_economics(prefix_tokens=4000, dynamic_input_tokens=200, requests_per_hour=60.0, ttl_minutes=5.0, ttl_mode="fixed")
    assert fixed["expected_requests_per_ttl"] == pytest.approx(5.0)
    assert fixed["cache_hit_rate_pct"] == pytest.approx(83.33, abs=0.05)


def test_cache_sensitivity_grid_counts() -> None:
    res = cache_sensitivity_grid(prefix_tokens=4000, reuse_counts=[0.0, 2.0, 10.0], read_multipliers=[0.10, 0.50])
    assert res["cell_count"] == 6
    assert res["profitable_cells"] == 4


def test_rank_prompt_endpoints_orders_by_savings() -> None:
    res = rank_prompt_endpoints(
        [
            {"endpoint": "tiny", "prefix_tokens": 400, "requests_per_hour": 500},
            {"endpoint": "cold", "prefix_tokens": 5000, "requests_per_hour": 0.1},
            {"endpoint": "hot", "prefix_tokens": 10000, "requests_per_hour": 200},
        ]
    )
    assert res["endpoint_count"] == 3
    assert res["endpoints"][0]["endpoint"] == "hot"
    assert res["endpoints"][0]["recommended_action"] == "enable_caching"
    actions = {e["endpoint"]: e["recommended_action"] for e in res["endpoints"]}
    assert actions["tiny"] == "pad_or_skip_below_min_tokens"
    assert actions["cold"] == "use_longer_ttl_or_skip"


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="ttl_mode"):
        simulate_ttl_economics(prefix_tokens=2000, dynamic_input_tokens=100, requests_per_hour=10, ttl_mode="bad")
    with pytest.raises(ValueError, match="non-empty"):
        cache_sensitivity_grid(prefix_tokens=2000, reuse_counts=[])
    with pytest.raises(ValueError, match="non-empty"):
        cache_sensitivity_grid(prefix_tokens=2000, read_multipliers=[])
    with pytest.raises(ValueError, match="non-empty"):
        rank_prompt_endpoints([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("calculate_cache_breakeven", {"prefix_tokens": 4096, "input_price_per_1m": 3.0})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
