"""Tests for webhook-ack-sla plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_ack_sla as mod


def _samples() -> list[dict]:
    return [
        {"endpoint": "fast-hook", "latency_ms": 40},
        {"endpoint": "fast-hook", "latency_ms": 80},
        {"endpoint": "fast-hook", "latency_ms": 120},
        {"endpoint": "slow-sync", "latency_ms": 800},
        {"endpoint": "slow-sync", "latency_ms": 2200},
        {"endpoint": "slow-sync", "latency_ms": 4500},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-ack-sla"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_audit_ack_latency() -> None:
    rep = mod.audit_ack_latency(_samples(), timeout_ms=3000, sla_p99_ms=1000)
    assert rep["all_compliant"] is False
    assert rep["breaching_endpoints"] == ["slow-sync"]
    by_ep = {e["endpoint"]: e for e in rep["endpoints"]}
    assert by_ep["fast-hook"]["sla_compliant"] is True
    assert by_ep["slow-sync"]["timeout_count"] == 1


def test_simulate_retry_storm() -> None:
    storm = mod.simulate_retry_storm(base_rate_per_sec=100, timeout_rate=0.5, max_retries=4, rounds=6)
    assert storm["peak_amplification"] > 1.9
    assert storm["storm_risk"] in {"elevated", "critical"}
    assert storm["timeline"][0]["amplification"] == 1.0


def test_estimate_queue_offload() -> None:
    off = mod.estimate_queue_offload(_samples(), timeout_ms=3000, enqueue_p99_ms=25.0)
    assert off["recommend_offload"] is True
    assert off["p99_reduction_pct"] > 99.0
    assert off["projected_async_timeout_pct"] == 0.0


def test_predict_burst_drops() -> None:
    drop = mod.predict_burst_drops(arrival_rate_per_sec=150, service_rate_per_sec=100, burst_duration_sec=10, queue_capacity=200)
    assert drop["will_overflow"] is True
    assert drop["dropped_events"] == 300.0
    assert drop["drop_rate_pct"] == 20.0
    assert drop["time_to_overflow_sec"] == 4.0


def test_render_sla_markdown() -> None:
    md = mod.render_sla_markdown(_samples(), title="Receiver SLA")
    assert "# Receiver SLA" in md["content"]
    assert "`slow-sync`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("audit_ack_latency", {"samples": []})["ok"] is False
    assert mod.handle_tool("simulate_retry_storm", {"base_rate_per_sec": 10, "timeout_rate": 2.0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "audit_ack_latency", "--args", json.dumps({"samples": _samples()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["endpoint_count"] == 2
