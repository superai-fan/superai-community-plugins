"""Unit tests for agent-retry-policy plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_policy_matrix,
    classify_failure,
    handle_tool_call,
    simulate_backoff,
    step_circuit_breaker,
)
from src.agent_retry_policy import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-retry-policy"
    assert {t["name"] for t in TOOL_SPEC} == {
        "classify_failure",
        "simulate_backoff",
        "evaluate_circuit_breaker",
        "build_policy_matrix",
    }


def test_classify_failure_categories_and_idempotency():
    r1 = classify_failure("429 rate limit exceeded", idempotent=True)
    assert r1["category"] == "rate_limit"
    assert r1["retryable"] is True

    r2 = classify_failure("504 gateway timeout", idempotent=False)
    assert r2["retryable"] is False
    assert r2["warning"] is not None

    r3 = classify_failure("422 validation error: missing required field")
    assert r3["category"] == "schema_error"
    assert r3["recommended_action"] == "repair_arguments"

    r4 = classify_failure("401 unauthorized token")
    assert r4["category"] == "auth_error"
    assert r4["retryable"] is False


def test_simulate_backoff_deterministic_and_budget():
    none_j = simulate_backoff(max_retries=3, base_delay_ms=100, multiplier=2.0, jitter="none", budget_ms=1000)
    assert [a["delay_ms"] for a in none_j["attempts"]] == [100, 200, 400]
    assert none_j["within_budget"] is True

    tight = simulate_backoff(max_retries=4, base_delay_ms=500, jitter="none", budget_ms=800)
    assert tight["within_budget"] is False
    assert tight["budget_exceeded_at_retry"] == 2

    f1 = simulate_backoff(jitter="full", seed=99)
    f2 = simulate_backoff(jitter="full", seed=99)
    assert f1["attempts"] == f2["attempts"]


def test_circuit_breaker_trip_and_recover():
    events = ["fail", "fail", "fail", "ok", "ok", "ok", "ok"]
    res = step_circuit_breaker(events, failure_threshold=3, recovery_probes=2, cooldown_events=2)
    assert res["trip_count"] == 1
    assert res["blocked_call_count"] == 1
    assert res["final_state"] == "closed"


def test_build_policy_matrix_flags_unsafe_retry():
    res = build_policy_matrix(
        [
            {"name": "charge_card", "idempotent": False, "max_retries": 3},
            {"name": "fetch_status", "idempotent": True, "max_retries": 3},
            {"name": "storm_tool", "idempotent": True, "max_retries": 8},
        ]
    )
    codes = {w["code"] for w in res["warnings"]}
    assert "UNSAFE_NON_IDEMPOTENT_RETRY" in codes
    assert "EXCESSIVE_RETRY_CAP" in codes


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="jitter"):
        simulate_backoff(jitter="chaotic")
    res = handle_tool_call("evaluate_circuit_breaker", {"events": ["ok", "ok"]})
    assert res["final_state"] == "closed"


def test_classify_not_found_and_conflict():
    assert classify_failure("404 not found")["category"] == "not_found"
    assert classify_failure("409 conflict detected")["category"] == "conflict"


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"error_message": "503 service unavailable"})
    assert main(["--tool", "classify_failure", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["category"] == "transient_server"
