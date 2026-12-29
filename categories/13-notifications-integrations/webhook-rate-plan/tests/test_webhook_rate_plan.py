"""Unit tests for webhook-rate-plan."""

from __future__ import annotations

import json

import pytest

from src.webhook_rate_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_tenant_concurrency,
    handle_tool_call,
    main,
    plan_burst_backoff,
    simulate_outbound_queue,
    size_worker_pool,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-rate-plan"
    assert [t["name"] for t in TOOL_SPEC] == [
        "size_worker_pool",
        "allocate_tenant_concurrency",
        "simulate_outbound_queue",
        "plan_burst_backoff",
    ]


def test_size_worker_pool_littles_law() -> None:
    res = size_worker_pool(peak_eps=100, avg_latency_ms=250, failure_rate_pct=10, max_retries=3, target_utilization=0.7)
    assert res["retry_amplification"] > 1.1
    assert res["recommended_workers"] > 35
    assert res["estimated_queue_memory_mb"] > 0


def test_allocate_tenant_concurrency_floors_and_weights() -> None:
    res = allocate_tenant_concurrency(
        total_slots=20,
        tenants=[
            {"tenant_id": "t-enterprise", "weight": 3, "min_floor": 4, "max_cap": 15},
            {"tenant_id": "t-pro", "weight": 1, "min_floor": 2, "max_cap": 10},
        ],
    )
    assert res["starvation_safe"] is True
    assert res["allocated_slots"] == 20
    ent = next(t for t in res["tenants"] if t["tenant_id"] == "t-enterprise")
    pro = next(t for t in res["tenants"] if t["tenant_id"] == "t-pro")
    assert ent["allocated_slots"] > pro["allocated_slots"]


def test_allocate_rejects_excessive_floors() -> None:
    with pytest.raises(ValueError, match="exceeds total_slots"):
        allocate_tenant_concurrency(5, [{"tenant_id": "a", "min_floor": 4}, {"tenant_id": "b", "min_floor": 3}])


def test_simulate_outbound_queue_spike_and_drops() -> None:
    res = simulate_outbound_queue(
        arrivals_per_second=[50, 200, 200, 30, 20],
        worker_capacity_eps=100,
        max_queue_depth=180,
        failure_rate_pct=10,
    )
    assert res["total_arrived"] == 500.0
    assert res["total_dropped"] > 0
    assert res["peak_queue_depth"] <= 180.0
    assert res["peak_est_wait_sec"] > 0


def test_plan_burst_backoff_high_failure_triggers_breaker() -> None:
    plan = plan_burst_backoff(peak_eps=120, avg_latency_ms=300, failure_rate_pct=20, tenant_count=6, target_p95_wait_sec=2.0)
    assert any("circuit breaker" in r for r in plan["recommendations"])
    assert any("high-priority lane" in r for r in plan["recommendations"])


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="positive"):
        size_worker_pool(peak_eps=0)
    with pytest.raises(ValueError, match="non-empty"):
        simulate_outbound_queue([], worker_capacity_eps=10)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("size_worker_pool", {"peak_eps": 50})
    assert out["ok"] is True
    assert out["result"]["recommended_workers"] >= 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
