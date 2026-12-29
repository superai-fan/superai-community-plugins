"""Unit tests for token-retry-cost."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_error_code_waste,
    compare_retry_caps,
    handle_tool_call,
    model_retry_amplification,
    simulate_agent_loop_cost,
)
from src.token_retry_cost import main


def test_model_retry_amplification_increases_cost() -> None:
    res = model_retry_amplification(
        monthly_tasks=100_000,
        base_cost_per_call_usd=0.02,
        failure_rate_pct=20.0,
        max_retries=3,
        billed_failure_fraction_pct=100.0,
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["amplification_multiplier"] > 1.2
    assert res["completion_rate_pct"] == pytest.approx(99.84, abs=0.05)
    assert res["monthly_projection"]["wasted_retry_cost_usd"] > 300.0


def test_model_retry_zero_failure_no_waste() -> None:
    res = model_retry_amplification(monthly_tasks=10_000, base_cost_per_call_usd=0.05, failure_rate_pct=0.0)
    assert res["expected_attempts_per_task"] == 1.0
    assert res["monthly_projection"]["wasted_retry_cost_usd"] == 0.0
    assert res["amplification_multiplier"] == pytest.approx(1.0)


def test_simulate_agent_loop_cost_compounds_steps() -> None:
    res = simulate_agent_loop_cost(
        steps_per_task=5,
        base_cost_per_step_usd=0.01,
        self_correct_rate_pct=25.0,
        max_loops_per_step=2,
        loop_context_growth_pct=30.0,
    )
    assert res["cost_amplification_multiplier"] > 1.3
    assert res["end_to_end_success_rate_pct"] < res["step_success_rate_pct"]


def test_compare_retry_caps_monotonic_completion() -> None:
    res = compare_retry_caps(monthly_tasks=50_000, base_cost_per_call_usd=0.02, failure_rate_pct=20.0, candidate_caps=[0, 1, 3])
    assert res["caps_tested"] == 3
    assert res["results"][2]["completion_rate_pct"] > res["results"][0]["completion_rate_pct"]
    assert res["results"][2]["total_billed_cost_usd"] > res["results"][0]["total_billed_cost_usd"]


def test_analyze_error_code_waste_ranks_desc() -> None:
    res = analyze_error_code_waste(
        [
            {"error_code": "429", "retry_count": 500, "billed_cost_usd": 12.0},
            {"error_code": "timeout", "retry_count": 200, "billed_cost_usd": 85.0},
            {"error_code": "timeout", "retry_count": 50, "billed_cost_usd": 15.0},
        ]
    )
    assert res["total_retries"] == 750
    assert res["by_error_code"][0]["error_code"] == "timeout"
    assert res["by_error_code"][0]["billed_cost_usd"] == pytest.approx(100.0)


def test_unbilled_failures_have_zero_waste() -> None:
    res = model_retry_amplification(
        monthly_tasks=10_000,
        base_cost_per_call_usd=0.02,
        failure_rate_pct=20.0,
        max_retries=2,
        billed_failure_fraction_pct=0.0,
    )
    assert res["monthly_projection"]["wasted_retry_cost_usd"] == 0.0


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="between 0 and 99.9"):
        model_retry_amplification(monthly_tasks=100, base_cost_per_call_usd=0.01, failure_rate_pct=100.0)
    with pytest.raises(ValueError, match="non-empty"):
        compare_retry_caps(monthly_tasks=100, base_cost_per_call_usd=0.01, candidate_caps=[])
    with pytest.raises(ValueError, match="non-empty"):
        analyze_error_code_waste([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("model_retry_amplification", {"monthly_tasks": 1000, "base_cost_per_call_usd": 0.01})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
