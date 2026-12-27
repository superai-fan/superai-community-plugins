"""Tests for superai-hybrid-route-switch."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import hybrid_route_switch as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-hybrid-route-switch"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_privacy_and_pii_routing() -> None:
    res = mod.decide_route("superai-x", privacy_level="confidential")
    assert res["route"] == "local_bridge"
    assert "privacy_block:confidential>internal" in res["reasons"]

    pii_cloud_only = mod.decide_route("superai-x", execution_mode="cloud_mcp", contains_pii=True)
    assert pii_cloud_only["route"] == "blocked"
    assert "pii_detected_local_only" in pii_cloud_only["reasons"]


def test_latency_payload_and_offline_routing() -> None:
    slow = mod.decide_route("superai-x", cloud_latency_ms=650, local_latency_ms=120)
    assert slow["route"] == "local_bridge"
    assert "cloud_latency_above_threshold" in slow["reasons"]

    big = mod.decide_route("superai-x", estimated_payload_kb=1024)
    assert big["route"] == "local_bridge"
    assert "payload_exceeds_cloud_limit" in big["reasons"]

    offline = mod.decide_route("superai-x", offline=True)
    assert offline["route"] == "local_bridge"
    assert "offline_mode" in offline["reasons"]

    fast_cloud = mod.decide_route("superai-x", privacy_level="public", cloud_latency_ms=80, local_latency_ms=110)
    assert fast_cloud["route"] == "cloud_mcp"


def test_circuit_breaker_lifecycle() -> None:
    s1 = mod.record_outcome("failure", circuit={}, now_ts=10, failure_threshold=2)
    assert s1["state"] == "closed"
    s2 = mod.record_outcome("failure", circuit=s1, now_ts=12, failure_threshold=2, error="timeout")
    assert s2["state"] == "open"
    assert s2["transitioned"] is True

    # Still open before recovery window.
    blocked_cloud = mod.decide_route("superai-x", circuit=s2, now_ts=20, policy={"recovery_timeout_s": 30})
    assert blocked_cloud["route"] == "local_bridge"
    assert blocked_cloud["circuit_state"] == "open"

    # Moves to half_open after recovery window.
    probe = mod.decide_route("superai-x", circuit=s2, now_ts=50, policy={"recovery_timeout_s": 30})
    assert probe["circuit_state"] == "half_open"
    assert probe["route"] == "cloud_mcp"
    assert probe["timeout_ms"] <= 2000

    # Two successes close the circuit.
    s3 = mod.record_outcome("success", circuit=s2, now_ts=50, recovery_timeout_s=30, half_open_successes=2)
    assert s3["state"] == "half_open"
    s4 = mod.record_outcome("success", circuit=s3, now_ts=52, recovery_timeout_s=30, half_open_successes=2)
    assert s4["state"] == "closed"
    assert s4["failure_count"] == 0


def test_simulate_routes_batch() -> None:
    batch = [
        {"plugin_id": "a", "privacy_level": "public"},
        {"plugin_id": "b", "privacy_level": "secret"},
        {"plugin_id": "c", "execution_mode": "cloud_mcp", "offline": True},
    ]
    sim = mod.simulate_routes(batch)
    assert sim["total"] == 3
    assert sim["summary"] == {"cloud_mcp": 1, "local_bridge": 1, "blocked": 1}


def test_handle_tool_validation_and_errors() -> None:
    assert mod.handle_tool("missing", {})["ok"] is False
    assert mod.handle_tool("decide_route", {"plugin_id": "x", "privacy_level": "invalid"})["ok"] is False
    assert mod.handle_tool("record_outcome", {"outcome": "maybe"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == "superai-hybrid-route-switch"
    assert len(spec["tools"]) == 3

    rc = mod.main(["--tool", "decide_route", "--args", json.dumps({"plugin_id": "demo", "offline": True})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["route"] == "local_bridge"
