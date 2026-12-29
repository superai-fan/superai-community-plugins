"""Unit tests for webhook-retry-sim."""

from __future__ import annotations

import json

import pytest

from src.webhook_retry_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_delivery_sla,
    handle_tool_call,
    main,
    plan_dlq_thresholds,
    simulate_idempotency_window,
    simulate_retry_schedule,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-retry-sim"
    assert [t["name"] for t in TOOL_SPEC] == [
        "simulate_retry_schedule",
        "plan_dlq_thresholds",
        "simulate_idempotency_window",
        "estimate_delivery_sla",
    ]


def test_simulate_retry_schedule_deterministic_and_capped() -> None:
    r1 = simulate_retry_schedule(
        endpoint_url="https://hooks.example.org/events",
        base_delay_seconds=2,
        multiplier=2,
        max_delay_seconds=10,
        max_attempts=6,
        jitter="full",
        seed=123,
    )
    r2 = simulate_retry_schedule(
        endpoint_url="https://hooks.example.org/events",
        base_delay_seconds=2,
        multiplier=2,
        max_delay_seconds=10,
        max_attempts=6,
        jitter="full",
        seed=123,
    )
    assert r1["simulation_id"] == r2["simulation_id"]
    assert r1["schedule"] == r2["schedule"]
    assert len(r1["schedule"]) == 6
    assert r1["schedule"][0]["actual_wait_seconds"] == 0.0
    assert all(step["actual_wait_seconds"] <= 10.0 for step in r1["schedule"])


def test_simulate_retry_schedule_modes_and_validation() -> None:
    none_mode = simulate_retry_schedule(base_delay_seconds=2, multiplier=2, max_delay_seconds=60, max_attempts=4, jitter="none")
    assert [s["actual_wait_seconds"] for s in none_mode["schedule"]] == [0.0, 2.0, 4.0, 8.0]

    equal_mode = simulate_retry_schedule(base_delay_seconds=4, multiplier=2, max_delay_seconds=60, max_attempts=3, jitter="equal", seed=7)
    assert equal_mode["schedule"][1]["actual_wait_seconds"] >= 2.0

    decor = simulate_retry_schedule(base_delay_seconds=2, max_delay_seconds=30, max_attempts=4, jitter="decorrelated", seed=9)
    assert all(s["actual_wait_seconds"] <= 30.0 for s in decor["schedule"])

    with pytest.raises(ValueError, match="scheme"):
        simulate_retry_schedule(endpoint_url="ftp://hooks.example.org/x")
    with pytest.raises(ValueError, match="Unsupported jitter"):
        simulate_retry_schedule(jitter="chaotic")


def test_plan_dlq_thresholds_critical_vs_standard() -> None:
    crit = plan_dlq_thresholds(
        events_per_minute=200,
        failure_rate_pct=25,
        poison_rate_pct=3.0,
        max_attempts=5,
        tier="critical",
    )
    assert crit["circuit_breaker"]["open_on_failure_rate_pct"] == 10.0
    assert crit["retry_amplification_factor"] > 1.25
    assert any("400/422" in rec for rec in crit["recommendations"])
    assert crit["estimated_dlq_events_per_hour"] > 0

    with pytest.raises(ValueError, match="Unsupported tier"):
        plan_dlq_thresholds(tier="platinum")


def test_simulate_idempotency_window_dedup_and_expiry() -> None:
    events = [
        {"idempotency_key": "evt-1", "timestamp": "2026-06-20T10:00:00Z", "event_type": "order.paid"},
        {"idempotency_key": "evt-1", "timestamp": "2026-06-20T10:10:00Z", "event_type": "order.paid"},
        {"idempotency_key": "evt-2", "timestamp": "2026-06-20T10:20:00Z", "event_type": "order.shipped"},
        {"idempotency_key": "evt-1", "timestamp": "2026-06-20T11:30:00Z", "event_type": "order.paid"},
    ]
    res = simulate_idempotency_window(events, ttl_seconds=3600, bytes_per_key=128)
    assert res["total_events"] == 4
    assert res["duplicates_suppressed"] == 1
    assert res["expired_replays"] == 1
    assert res["accepted_count"] == 3
    assert res["peak_active_keys"] == 2
    assert res["estimated_peak_memory_bytes"] == 256


def test_simulate_idempotency_window_validation() -> None:
    with pytest.raises(ValueError, match="ttl_seconds"):
        simulate_idempotency_window([], ttl_seconds=0)
    with pytest.raises(ValueError, match="idempotency_key"):
        simulate_idempotency_window([{"idempotency_key": "", "timestamp": "2026-06-20T10:00:00Z"}])


def test_estimate_delivery_sla_meets_and_misses() -> None:
    ok = estimate_delivery_sla(
        single_attempt_success_pct=90,
        base_delay_seconds=2,
        multiplier=2,
        max_attempts=5,
        jitter="full",
        sla_window_seconds=120,
        target_delivery_pct=99.5,
    )
    assert ok["eventual_delivery_pct"] == 99.999
    assert ok["sla_met"] is True
    assert ok["attempts_fitting_sla_window"] == 5

    tight = estimate_delivery_sla(
        single_attempt_success_pct=50,
        base_delay_seconds=30,
        multiplier=2,
        max_attempts=4,
        jitter="none",
        sla_window_seconds=10,
        target_delivery_pct=95.0,
    )
    assert tight["sla_met"] is False
    assert tight["attempts_fitting_sla_window"] == 1


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("plan_dlq_thresholds", {"events_per_minute": 60, "failure_rate_pct": 2})
    assert out["ok"] is True
    assert out["result"]["tier"] == "standard"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
