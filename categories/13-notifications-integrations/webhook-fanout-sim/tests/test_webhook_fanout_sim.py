"""Unit tests for webhook-fanout-sim."""

from __future__ import annotations

import json

import pytest

from src.webhook_fanout_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_slow_consumers,
    estimate_tail_amplification,
    handle_tool_call,
    main,
    model_circuit_shedding,
    simulate_fanout_queues,
)


def _subs() -> list[dict[str, object]]:
    return [
        {"name": "fast-billing", "capacity_eps": 200, "critical": True},
        {"name": "slow-analytics", "capacity_eps": 40, "critical": False},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-fanout-sim"
    assert [t["name"] for t in TOOL_SPEC] == [
        "simulate_fanout_queues",
        "detect_slow_consumers",
        "model_circuit_shedding",
        "estimate_tail_amplification",
    ]


def test_isolated_vs_shared_topology_hol_blocking() -> None:
    iso = simulate_fanout_queues(100, _subs(), duration_seconds=20, topology="isolated", queue_limit=500)
    assert iso["head_of_line_impacted_subscribers"] == 0
    fast_iso = next(s for s in iso["subscribers"] if s["name"] == "fast-billing")
    assert fast_iso["dropped_events"] == 0.0

    shared = simulate_fanout_queues(100, _subs(), duration_seconds=20, topology="shared", queue_limit=500)
    assert shared["head_of_line_impacted_subscribers"] == 1
    fast_sh = next(s for s in shared["subscribers"] if s["name"] == "fast-billing")
    assert fast_sh["dropped_events"] > 0.0


def test_detect_slow_consumers_flags_saturated() -> None:
    res = detect_slow_consumers(100, _subs())
    assert res["saturated_count"] == 1
    assert res["subscribers"][0]["name"] == "slow-analytics"
    assert res["subscribers"][0]["risk"] == "saturated"


def test_model_circuit_shedding_drops_low_priority() -> None:
    events = [{"id": f"e{i}", "priority": "low"} for i in range(15)] + [{"id": "c1", "priority": "critical"}]
    res = model_circuit_shedding(events, capacity_per_tick=10, shed_threshold=5, min_kept_priority="high")
    assert res["shed_count"] > 0
    assert res["delivered_count"] + res["shed_count"] + res["remaining_backlog"] == 16


def test_estimate_tail_amplification_deterministic() -> None:
    r1 = estimate_tail_amplification(subscriber_count=12, single_p50_ms=40, single_p95_ms=150, single_p99_ms=350, iterations=300, seed=11)
    r2 = estimate_tail_amplification(subscriber_count=12, single_p50_ms=40, single_p95_ms=150, single_p99_ms=350, iterations=300, seed=11)
    assert r1 == r2
    assert r1["fanout_p95_ms"] >= r1["single_p95_ms"]
    assert r1["p95_amplification_factor"] >= 1.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported topology"):
        simulate_fanout_queues(10, _subs(), topology="mesh")
    with pytest.raises(ValueError, match="p50 <= p95 <= p99"):
        estimate_tail_amplification(single_p50_ms=200, single_p95_ms=100, single_p99_ms=300)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("detect_slow_consumers", {"incoming_eps": 50, "subscribers": _subs()})
    assert out["ok"] is True
    assert out["result"]["saturated_count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_zero_drop_healthy_fanout() -> None:
    res = simulate_fanout_queues(20, _subs(), duration_seconds=10, topology="isolated")
    assert res["total_dropped_events"] == 0.0
