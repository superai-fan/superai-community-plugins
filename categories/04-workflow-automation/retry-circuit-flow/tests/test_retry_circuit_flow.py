"""Tests for retry-circuit-flow plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import retry_circuit_flow as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-retry-circuit-flow"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_backoff_exponential_and_linear() -> None:
    exp = mod.generate_backoff_schedule(4, strategy="exponential", base_delay_ms=100, multiplier=2, max_delay_ms=500)
    assert [e["scheduled_delay_ms"] for e in exp["schedule"]] == [100.0, 200.0, 400.0, 500.0]
    assert exp["total_wait_ms"] == 1200.0

    lin = mod.generate_backoff_schedule(3, strategy="linear", base_delay_ms=150, max_delay_ms=1000)
    assert [e["scheduled_delay_ms"] for e in lin["schedule"]] == [150.0, 300.0, 450.0]


def test_backoff_jitter_and_decorrelated_determinism() -> None:
    a = mod.generate_backoff_schedule(5, strategy="decorrelated_jitter", base_delay_ms=100, max_delay_ms=1500, seed=7)
    b = mod.generate_backoff_schedule(5, strategy="decorrelated_jitter", base_delay_ms=100, max_delay_ms=1500, seed=7)
    assert a["schedule"] == b["schedule"]
    assert all(100.0 <= e["scheduled_delay_ms"] <= 1500.0 for e in a["schedule"])

    eq = mod.generate_backoff_schedule(4, strategy="exponential", base_delay_ms=200, max_delay_ms=2000, jitter="equal", seed=3)
    assert all(e["capped_delay_ms"] / 2 <= e["scheduled_delay_ms"] <= e["capped_delay_ms"] for e in eq["schedule"])


def test_backoff_fibonacci_and_validation() -> None:
    fib = mod.generate_backoff_schedule(5, strategy="fibonacci", base_delay_ms=100, max_delay_ms=5000)
    assert [e["scheduled_delay_ms"] for e in fib["schedule"]] == [100.0, 200.0, 300.0, 500.0, 800.0]
    assert mod.handle_tool("generate_backoff_schedule", {"attempts": 0})["ok"] is False
    assert mod.handle_tool("generate_backoff_schedule", {"attempts": 3, "strategy": "unknown"})["ok"] is False


def test_circuit_breaker_full_lifecycle() -> None:
    events = [
        {"t_ms": 0, "outcome": "failure"},
        {"t_ms": 100, "outcome": "failure"},
        {"t_ms": 200, "outcome": "timeout"},
        {"t_ms": 300, "outcome": "success"},
        {"t_ms": 1500, "outcome": "success"},
        {"t_ms": 1600, "outcome": "success"},
    ]
    res = mod.simulate_circuit_breaker(
        events,
        failure_threshold=3,
        success_threshold=2,
        recovery_timeout_ms=1000,
        half_open_max_calls=2,
    )
    assert res["final_state"] == "closed"
    assert res["open_count"] == 1
    assert res["half_open_count"] == 1
    assert res["close_count"] == 1
    assert res["summary"]["rejected"] == 1


def test_circuit_breaker_sliding_window_and_half_open_reopen() -> None:
    outcomes = ["success", "failure", "success", "failure", "failure"]
    res = mod.simulate_circuit_breaker(
        outcomes,
        sliding_window_size=4,
        failure_rate_threshold=0.75,
        recovery_timeout_ms=500,
        default_step_ms=600,
    )
    assert res["open_count"] == 1

    reopen = mod.simulate_circuit_breaker(
        [
            {"t_ms": 0, "outcome": "failure"},
            {"t_ms": 100, "outcome": "failure"},
            {"t_ms": 2000, "outcome": "failure"},
        ],
        failure_threshold=2,
        recovery_timeout_ms=1000,
    )
    assert reopen["final_state"] == "open"
    assert reopen["open_count"] == 2


def test_rate_limiter_token_bucket_per_key() -> None:
    events = [
        {"t_ms": 0, "key": "a", "cost": 2},
        {"t_ms": 100, "key": "a", "cost": 2},
        {"t_ms": 100, "key": "b", "cost": 3},
        {"t_ms": 2000, "key": "a", "cost": 2},
    ]
    res = mod.simulate_rate_limiter("token_bucket", events, capacity=3, refill_rate_per_sec=1.0)
    assert [d["allowed"] for d in res["decisions"]] == [True, False, True, True]
    assert res["decisions"][1]["retry_after_ms"] > 0
    assert res["per_key"]["b"]["allowed"] == 1


def test_rate_limiter_sliding_window() -> None:
    events = [0, 100, 200, 300, 1050]
    res = mod.simulate_rate_limiter("sliding_window", events, window_ms=1000, max_requests=3)
    assert [d["allowed"] for d in res["decisions"]] == [True, True, True, False, True]
    assert res["denied"] == 1
    assert res["decisions"][3]["retry_after_ms"] == 700.0


def test_analyze_retry_budget_storm_and_healthy() -> None:
    storm = mod.analyze_retry_budget(baseline_rps=100, error_rate=0.6, max_retries=4, retry_budget_ratio=0.2)
    assert storm["within_budget"] is False
    assert storm["retry_storm_risk"] == "high"
    assert storm["load_amplification_factor"] > 2.0
    assert storm["recommendations"]

    healthy = mod.analyze_retry_budget(baseline_rps=50, error_rate=0.02, max_retries=2, retry_budget_ratio=0.2)
    assert healthy["within_budget"] is True
    assert healthy["retry_storm_risk"] == "low"
    assert healthy["meets_sla_assuming_independence"] is True


def test_evaluate_resilience_policy_and_cli(capsys) -> None:
    bad = mod.evaluate_resilience_policy({"retry": {"max_retries": 8, "jitter": "none"}})
    assert bad["verdict"] == "fail"
    codes = {f["code"] for f in bad["findings"]}
    assert {"excessive_retries", "missing_jitter", "missing_circuit_breaker"}.issubset(codes)

    good = mod.evaluate_resilience_policy({
        "caller_timeout_ms": 5000,
        "retry": {"enabled": True, "max_retries": 3, "jitter": "full", "base_delay_ms": 100, "max_delay_ms": 1000, "multiplier": 2},
        "circuit_breaker": {"enabled": True, "failure_threshold": 5, "recovery_timeout_ms": 15000},
        "rate_limit": {"enabled": True, "mode": "token_bucket"},
    })
    assert good["verdict"] == "pass"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_backoff_schedule", "--args", json.dumps({"attempts": 2})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["tool"] == "generate_backoff_schedule"

    assert mod.main(["--tool", "nonexistent", "--args", "{}"]) == 1
    assert mod.main(["--tool", "generate_backoff_schedule", "--args", "{bad"]) == 2
