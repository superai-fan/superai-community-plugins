"""Unit tests for tool-latency-sim."""

from __future__ import annotations

import pytest

from src.tool_latency_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_execution_modes,
    find_critical_path,
    handle_tool_call,
    recommend_parallel_batches,
    simulate_retry_tails,
)


DAG_STEPS = [
    {"id": "fetch_docs", "p50_ms": 200, "p95_ms": 320, "retry_prob": 0.15, "backoff_ms": 80},
    {"id": "fetch_user", "p50_ms": 100, "p95_ms": 160, "retry_prob": 0.05, "backoff_ms": 40},
    {"id": "fetch_mem", "p50_ms": 150, "p95_ms": 220, "retry_prob": 0.1, "backoff_ms": 50},
    {"id": "synthesize", "p50_ms": 120, "p95_ms": 180, "depends_on": ["fetch_docs", "fetch_user", "fetch_mem"]},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-tool-latency-sim"
    assert len(TOOL_SPEC) == 4


def test_compare_execution_modes_speedup() -> None:
    res = compare_execution_modes(DAG_STEPS, max_concurrency=3)
    assert res["serial_ms"] == 570.0
    assert res["parallel_ms"] == 320.0
    assert res["speedup_factor"] > 1.7
    assert res["critical_path_ids"] == ["fetch_docs", "synthesize"]


def test_find_critical_path_slack() -> None:
    res = find_critical_path(DAG_STEPS)
    assert res["critical_path_ms"] == 320.0
    by_id = {n["id"]: n for n in res["node_schedule"]}
    assert by_id["fetch_docs"]["is_critical"] is True
    assert by_id["fetch_user"]["slack_ms"] == 100.0
    assert by_id["fetch_mem"]["slack_ms"] == 50.0


def test_simulate_retry_tails_deterministic() -> None:
    r1 = simulate_retry_tails(DAG_STEPS, max_concurrency=3, runs=200, seed=7)
    r2 = simulate_retry_tails(DAG_STEPS, max_concurrency=3, runs=200, seed=7)
    assert r1 == r2
    assert r1["serial"]["p95_ms"] >= r1["parallel"]["p95_ms"]
    assert r1["parallel"]["p99_ms"] >= r1["parallel"]["p50_ms"]


def test_recommend_parallel_batches_capped() -> None:
    res = recommend_parallel_batches(DAG_STEPS, max_concurrency=2)
    assert all(w["parallel_width"] <= 2 for w in res["waves"])
    assert res["waves"][-1]["step_ids"] == ["synthesize"]


def test_cycle_detection_raises() -> None:
    cyclic = [
        {"id": "a", "p50_ms": 50, "depends_on": ["b"]},
        {"id": "b", "p50_ms": 50, "depends_on": ["a"]},
    ]
    with pytest.raises(ValueError, match="cycle"):
        find_critical_path(cyclic)


def test_unknown_dependency_raises() -> None:
    with pytest.raises(ValueError, match="unknown step"):
        compare_execution_modes([{"id": "a", "p50_ms": 50, "depends_on": ["ghost"]}])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("compare_execution_modes", {"steps": DAG_STEPS, "max_concurrency": 2})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["parallel_ms"] < res["serial_ms"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
