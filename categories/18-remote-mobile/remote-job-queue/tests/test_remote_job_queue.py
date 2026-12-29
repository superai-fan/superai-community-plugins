"""Unit tests for remote-job-queue."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_mmc_queue,
    check_priority_starvation,
    evaluate_retry_headroom,
    handle_tool_call,
    size_worker_pool,
)
from src.remote_job_queue import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-remote-job-queue"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_mmc_queue",
        "size_worker_pool",
        "check_priority_starvation",
        "evaluate_retry_headroom",
    }


def test_analyze_mmc_queue_stable_and_littles_law() -> None:
    res = analyze_mmc_queue(arrival_rate_per_sec=8.0, avg_service_ms=250.0, workers=4)
    assert res["stable"] is True
    assert res["utilization_pct"] == 50.0
    assert res["mean_queue_wait_ms"] > 0
    # Little's Law: L = lambda * W
    expected_l = 8.0 * (res["mean_system_time_ms"] / 1000.0)
    assert abs(res["avg_in_system"] - expected_l) < 0.05


def test_analyze_mmc_queue_overloaded() -> None:
    res = analyze_mmc_queue(arrival_rate_per_sec=10.0, avg_service_ms=500.0, workers=4)
    assert res["stable"] is False
    assert res["utilization_pct"] >= 100.0


def test_size_worker_pool_meets_sla() -> None:
    sized = size_worker_pool(arrival_rate_per_sec=20.0, avg_service_ms=200.0, max_wait_ms=100.0, max_utilization_pct=75.0)
    assert sized["found"] is True
    assert sized["recommended_workers"] >= 6
    assert sized["metrics"]["utilization_pct"] <= 75.0
    assert sized["metrics"]["mean_queue_wait_ms"] <= 100.0


def test_check_priority_starvation() -> None:
    starved = check_priority_starvation(
        10.0,
        [
            {"name": "critical", "priority": 3, "arrival_rate_per_sec": 7.0, "reserved_pct": 0},
            {"name": "default", "priority": 2, "arrival_rate_per_sec": 3.0, "reserved_pct": 0},
            {"name": "bulk", "priority": 1, "arrival_rate_per_sec": 2.0, "reserved_pct": 0},
        ],
    )
    assert starved["healthy"] is False
    assert "bulk" in starved["starved_lanes"]

    protected = check_priority_starvation(
        12.0,
        [
            {"name": "critical", "priority": 3, "arrival_rate_per_sec": 6.0, "reserved_pct": 50},
            {"name": "bulk", "priority": 1, "arrival_rate_per_sec": 2.0, "reserved_pct": 20},
        ],
    )
    assert protected["healthy"] is True


def test_evaluate_retry_headroom() -> None:
    ok = evaluate_retry_headroom(5.0, avg_service_ms=200.0, workers=3, failure_rate=0.1, max_retries=2)
    assert ok["stable_under_retries"] is True
    assert ok["amplification_factor"] == 1.11

    bad = evaluate_retry_headroom(8.0, avg_service_ms=250.0, workers=3, failure_rate=0.4, max_retries=3)
    assert bad["stable_under_retries"] is False


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="positive"):
        analyze_mmc_queue(5.0, 0.0, 2)
    with pytest.raises(ValueError, match="1..500"):
        analyze_mmc_queue(5.0, 100.0, 0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("size_worker_pool", {"arrival_rate_per_sec": 5.0, "avg_service_ms": 200.0})
    assert res["found"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
