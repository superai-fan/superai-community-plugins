"""Tests for superai-openai-failover-gw."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import openai_failover_gw as mod  # noqa: E402


def _sample_gateways() -> list[dict]:
    return [
        {"id": "gw-primary", "base_url": "https://api.example.com/v1", "priority": 1, "weight": 3, "avg_latency_ms": 180},
        {"id": "gw-backup", "base_url": "https://api.example.org/v1", "priority": 2, "weight": 1, "avg_latency_ms": 120},
        {"id": "gw-disabled", "base_url": "https://api.example.net/v1", "priority": 0, "enabled": False},
    ]


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-openai-failover-gw"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_plan_route_strategies_and_model_filter() -> None:
    gateways = _sample_gateways()
    gateways[0]["models"] = ["model-a"]
    gateways[1]["models"] = ["model-a", "model-b"]

    prio = mod.plan_route(gateways, strategy="priority", model="model-a")
    assert prio["selected"] == "gw-primary"
    assert [g["id"] for g in prio["chain"]] == ["gw-primary", "gw-backup"]
    assert prio["skipped"] == [{"id": "gw-disabled", "reason": "disabled"}]

    fast = mod.plan_route(gateways, strategy="lowest_latency", model="model-a")
    assert fast["selected"] == "gw-backup"

    filtered = mod.plan_route(gateways, strategy="priority", model="model-b")
    assert filtered["selected"] == "gw-backup"
    assert any(s["reason"] == "model_not_supported" for s in filtered["skipped"])


def test_weighted_selection_is_deterministic() -> None:
    gateways = _sample_gateways()[:2]
    first = mod.plan_route(gateways, strategy="weighted", routing_key="req-42")
    second = mod.plan_route(gateways, strategy="weighted", routing_key="req-42")
    assert [g["id"] for g in first["chain"]] == [g["id"] for g in second["chain"]]
    assert first["backoff_ms"] == second["backoff_ms"]


def test_circuit_breaker_lifecycle() -> None:
    gw = {"id": "gw-primary", "avg_latency_ms": 150}
    gw = mod.record_gateway_outcome(gw, "failure", status_code=503, now_ts=10, failure_threshold=2)
    assert gw["circuit_state"] == "closed"
    gw = mod.record_gateway_outcome(gw, "failure", status_code=429, now_ts=15, failure_threshold=2)
    assert gw["circuit_state"] == "open"
    assert gw["transitioned"] is True

    # Still open at t=20
    blocked = mod.plan_route([gw], now_ts=20, recovery_timeout_s=30)
    assert blocked["selected"] is None
    assert blocked["skipped"][0]["reason"] == "circuit_open"

    # Moves to half_open after recovery timeout and closes after 2 successes.
    probe1 = mod.record_gateway_outcome(gw, "success", latency_ms=110, now_ts=50, recovery_timeout_s=30, half_open_successes=2)
    assert probe1["circuit_state"] == "half_open"
    probe2 = mod.record_gateway_outcome(probe1, "success", latency_ms=100, now_ts=55, recovery_timeout_s=30, half_open_successes=2)
    assert probe2["circuit_state"] == "closed"
    assert probe2["health_score"] > probe1["health_score"]


def test_non_retryable_status_does_not_failover() -> None:
    res = mod.simulate_failover(
        _sample_gateways()[:2],
        {
            "gw-primary": {"ok": False, "status_code": 400, "error": "bad_request"},
            "gw-backup": {"ok": True, "status_code": 200},
        },
    )
    assert res["ok"] is False
    assert res["attempt_count"] == 1
    assert res["selected_gateway"] == "gw-primary"


def test_simulate_failover_and_backoff() -> None:
    res = mod.simulate_failover(
        _sample_gateways()[:2],
        {
            "gw-primary": {"ok": False, "status_code": 502, "error": "upstream_down"},
            "gw-backup": {"ok": True, "status_code": 200, "content": "pong"},
        },
        base_backoff_ms=200.0,
        jitter_ratio=0.0,
    )
    assert res["ok"] is True
    assert res["selected_gateway"] == "gw-backup"
    assert res["attempt_count"] == 2
    assert res["total_backoff_ms"] == 200.0


def test_handle_tool_errors_and_cli(capsys) -> None:
    bad = mod.handle_tool("plan_route", {"gateways": []})
    assert bad["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    payload = json.dumps({"gateways": _sample_gateways()[:2], "strategy": "priority"})
    assert mod.main(["--tool", "plan_route", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["selected"] == "gw-primary"
