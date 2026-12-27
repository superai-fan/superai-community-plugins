"""Unit tests for api-retry-matrix."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_backoff_schedule,
    estimate_retry_amplification,
    evaluate_retry_decision,
    handle_tool_call,
    simulate_circuit_breaker,
)
from src.api_retry_matrix import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-api-retry-matrix"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "evaluate_retry_decision",
        "build_backoff_schedule",
        "simulate_circuit_breaker",
        "estimate_retry_amplification",
    }


def test_evaluate_retry_decision_idempotency_rules() -> None:
    get_503 = evaluate_retry_decision("GET", 503, attempt=1, max_attempts=3)
    assert get_503["should_retry"] is True
    assert get_503["next_attempt"] == 2

    post_no_key = evaluate_retry_decision("POST", 503, has_idempotency_key=False)
    assert post_no_key["should_retry"] is False
    assert post_no_key["reason"] == "non_idempotent_method_without_key"

    post_with_key = evaluate_retry_decision("POST", 429, has_idempotency_key=True, retry_after_sec=2.5)
    assert post_with_key["should_retry"] is True
    assert post_with_key["honor_retry_after_sec"] == 2.5


def test_evaluate_retry_decision_non_retryable_and_exhausted() -> None:
    assert evaluate_retry_decision("GET", 404)["should_retry"] is False
    assert evaluate_retry_decision("GET", 503, attempt=4, max_attempts=4)["reason"] == "max_attempts_exhausted"


def test_build_backoff_schedule_modes_and_retry_after() -> None:
    none_j = build_backoff_schedule(max_retries=3, base_ms=200, jitter="none")
    assert [s["delay_ms"] for s in none_j["schedule"]] == [200, 400, 800]

    ra = build_backoff_schedule(max_retries=3, base_ms=200, jitter="equal", retry_after_sec=1.5)
    assert ra["schedule"][0]["delay_ms"] >= 1500


def test_simulate_circuit_breaker_full_cycle() -> None:
    outcomes = ["fail", "fail", "fail", "fail", "fail", "ok", "ok"]
    sim = simulate_circuit_breaker(outcomes, failure_threshold=3, recovery_probes=2, open_cooldown_calls=2)
    assert sim["fast_failed_calls"] == 2
    assert sim["final_state"] == "closed"
    assert [(t["from"], t["to"]) for t in sim["transitions"]] == [
        ("closed", "open"),
        ("open", "half_open"),
        ("half_open", "closed"),
    ]


def test_simulate_circuit_breaker_reopens_on_probe_fail() -> None:
    outcomes = ["fail", "fail", "fail", "ok", "fail"]
    sim = simulate_circuit_breaker(outcomes, failure_threshold=3, recovery_probes=2, open_cooldown_calls=1)
    assert sim["final_state"] == "open"
    assert sim["transitions"][-1]["to"] == "open"


def test_estimate_retry_amplification_storm_detection() -> None:
    calm = estimate_retry_amplification(0.05, max_retries=3, retry_budget_pct=20.0)
    assert calm["budget_exceeded"] is False

    storm = estimate_retry_amplification(0.5, max_retries=3, retry_budget_pct=20.0)
    assert storm["budget_exceeded"] is True
    assert storm["amplification_factor"] == 1.875

    with pytest.raises(ValueError, match="between 0.0 and 0.95"):
        estimate_retry_amplification(1.2)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_backoff_schedule", {"max_retries": 2})
    assert len(res["schedule"]) == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
