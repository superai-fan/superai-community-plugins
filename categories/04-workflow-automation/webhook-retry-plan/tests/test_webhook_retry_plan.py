"""Tests for webhook-retry-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_retry_plan as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-retry-plan"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_build_retry_schedule_deterministic_and_cutoff() -> None:
    a = mod.build_retry_schedule(5, base_delay_sec=5, jitter="full", seed=9)
    b = mod.build_retry_schedule(5, base_delay_sec=5, jitter="full", seed=9)
    assert a["schedule"] == b["schedule"]
    assert a["schedule"][0]["scheduled_at_sec"] == 0.0

    cut = mod.build_retry_schedule(6, base_delay_sec=10, multiplier=2, jitter="none", dlq_after_sec=35)
    assert cut["dlq_cutoff_triggered"] is True
    assert cut["total_window_sec"] <= 35.0


def test_simulate_delivery_queue_retries_and_dlq() -> None:
    deliveries = [
        {"id": "d1", "endpoint": "ep1", "created_at_sec": 0, "responses": [503, 503, 200]},
        {"id": "d2", "endpoint": "ep1", "created_at_sec": 0, "responses": [400]},
        {"id": "d3", "endpoint": "ep2", "created_at_sec": 0, "responses": [500, 500, 500, 500]},
    ]
    res = mod.simulate_delivery_queue(deliveries, max_attempts=3, base_delay_sec=2, jitter="none")
    assert res["delivered_count"] == 1
    assert res["dlq_count"] == 2
    reasons = {item["id"]: item["reason"] for item in res["dlq"]}
    assert reasons["d2"] == "non_retryable_status"
    assert reasons["d3"] == "max_attempts_exhausted"


def test_simulate_delivery_queue_rate_cap_and_ordering() -> None:
    deliveries = [
        {"id": "a1", "endpoint": "slow", "created_at_sec": 0, "responses": [503, 200]},
        {"id": "a2", "endpoint": "slow", "created_at_sec": 0.1, "responses": [200]},
    ]
    res = mod.simulate_delivery_queue(
        deliveries,
        endpoint_rate_caps={"slow": 1.0},
        max_attempts=3,
        base_delay_sec=3.0,
        jitter="none",
        preserve_order=True,
    )
    times = {d["id"]: d["delivered_at_sec"] for d in res["delivered"]}
    assert times["a2"] >= times["a1"]
    assert res["order_delayed_events"] >= 1


def test_estimate_queue_metrics() -> None:
    m = mod.estimate_queue_metrics(events_per_sec=20, failure_prob=0.1, max_attempts=4, base_delay_sec=5)
    assert m["expected_attempts_per_event"] > 1.1
    assert m["required_worker_rps"] > 20.0
    assert m["expected_dlq_drop_rate"] == 0.0001
    assert m["expected_success_latency_sec"] > 0.0


def test_estimate_queue_metrics_validation() -> None:
    assert mod.handle_tool("estimate_queue_metrics", {"events_per_sec": 0, "failure_prob": 0.1, "max_attempts": 3})["ok"] is False
    assert mod.handle_tool("estimate_queue_metrics", {"events_per_sec": 1, "failure_prob": 1.5, "max_attempts": 3})["ok"] is False


def test_audit_webhook_policy_bad_and_good() -> None:
    bad = mod.audit_webhook_policy({
        "max_attempts": 20,
        "jitter": "none",
        "retry_statuses": [400, 404, 503],
        "dlq_enabled": False,
    })
    assert bad["verdict"] == "fail"
    codes = {f["code"] for f in bad["findings"]}
    assert {"retrying_permanent_4xx", "missing_dlq", "missing_jitter", "excessive_max_attempts"}.issubset(codes)

    good = mod.audit_webhook_policy({
        "max_attempts": 5,
        "jitter": "full",
        "retry_statuses": [429, 502, 503],
        "dlq_enabled": True,
        "endpoint_rate_cap_rps": 10,
        "signature_header": True,
        "idempotency_key": True,
    })
    assert good["verdict"] == "pass"


def test_plan_endpoint_tiers() -> None:
    tiers = mod.plan_endpoint_tiers(expected_rps=20)
    assert set(tiers["tiers"].keys()) == {"realtime", "standard", "bulk"}
    assert tiers["tiers"]["realtime"]["preserve_order"] is True
    assert tiers["tiers"]["realtime"]["max_delay_sec"] < tiers["tiers"]["bulk"]["max_delay_sec"]


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"max_attempts": 3, "base_delay_sec": 2, "jitter": "none"})
    assert mod.main(["--tool", "build_retry_schedule", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["attempt_count"] == 3

    assert mod.main(["--tool", "build_retry_schedule", "--args", "{bad"]) == 2
