"""Unit tests for rate-burst-model."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_limiters_and_size_burst,
    handle_tool_call,
    simulate_leaky_bucket,
    simulate_sliding_window,
    simulate_token_bucket,
)
from src.rate_burst_model import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rate-burst-model"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_token_bucket",
        "simulate_leaky_bucket",
        "simulate_sliding_window",
        "compare_limiters_and_size_burst",
    }


def test_token_bucket_absorbs_burst_then_throttles():
    res = simulate_token_bucket(arrivals=[20, 20, 5, 5], refill_rate=10, capacity=25)
    assert res["total_arrived"] == pytest.approx(50.0)
    assert res["total_dropped"] == pytest.approx(5.0)
    assert res["throttled_ticks"] == 1
    assert res["drop_rate"] == pytest.approx(0.1)


def test_token_bucket_custom_initial_tokens():
    res = simulate_token_bucket(arrivals=[10, 10], refill_rate=5, capacity=20, initial_tokens=0)
    assert res["total_accepted"] == pytest.approx(5.0)
    assert res["total_dropped"] == pytest.approx(15.0)


def test_leaky_bucket_queue_and_wait_percentiles():
    res = simulate_leaky_bucket(arrivals=[30, 5, 5, 5], drain_rate=10, queue_capacity=15)
    assert res["total_dropped"] == pytest.approx(5.0)
    assert res["overflow_ticks"] == 1
    assert res["peak_queue_depth"] == pytest.approx(15.0)
    assert res["p95_wait_ticks"] >= res["p50_wait_ticks"]


def test_sliding_window_blocks_excess():
    res = simulate_sliding_window(arrivals=[10, 10, 10, 0, 10], window_ticks=3, window_limit=25)
    assert res["total_accepted"] == pytest.approx(35.0)
    assert res["total_dropped"] == pytest.approx(5.0)
    assert res["peak_occupancy_pct"] == pytest.approx(100.0)


def test_compare_limiters_and_size_burst_dispatch():
    res = handle_tool_call(
        "compare_limiters_and_size_burst",
        {
            "arrivals": [40, 2, 2, 2, 2, 2],
            "sustained_rate": 10,
            "burst_capacity": 15,
            "window_ticks": 4,
            "target_drop_rate": 0.0,
        },
    )
    assert res["comparison"]["token_bucket"]["drop_rate"] > 0.0
    assert res["recommended_token_bucket_capacity"] >= 40.0
    assert res["achieved_drop_rate_at_recommended"] == 0.0


def test_zero_traffic_edge_case():
    res = simulate_token_bucket([0, 0, 0], refill_rate=5, capacity=10)
    assert res["drop_rate"] == 0.0
    assert res["throttled_ticks"] == 0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        simulate_token_bucket([], 10, 20)
    with pytest.raises(ValueError):
        simulate_leaky_bucket([1, 2], -1, 5)
    with pytest.raises(ValueError):
        simulate_sliding_window([1, 2], 0, 10)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
