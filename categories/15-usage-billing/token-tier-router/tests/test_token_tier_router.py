"""Unit tests for token-tier-router."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_pareto_frontier,
    generate_routing_policy,
    handle_tool_call,
    route_request_batch,
    score_task_complexity,
)
from src.token_tier_router import main


def _sample_requests() -> list[dict]:
    return [
        {"id": "r1", "input_tokens": 300, "expected_output_tokens": 100, "reasoning_steps": 1},
        {"id": "r2", "input_tokens": 2000, "expected_output_tokens": 800, "reasoning_steps": 3, "requires_code": True},
        {"id": "r3", "input_tokens": 6000, "expected_output_tokens": 2000, "reasoning_steps": 6, "requires_math": True, "high_stakes": True, "min_quality": 0.92},
        {"id": "r4", "input_tokens": 400, "expected_output_tokens": 120, "reasoning_steps": 1},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-token-tier-router"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_task_complexity",
        "route_request_batch",
        "compute_pareto_frontier",
        "generate_routing_policy",
    }


def test_score_task_complexity_separation():
    simple = score_task_complexity(200, 100, reasoning_steps=1)
    hard = score_task_complexity(8000, 2000, reasoning_steps=6, tool_calls=4, requires_code=True, requires_math=True, high_stakes=True)
    assert simple["suggested_tier"] == "nano"
    assert hard["suggested_tier"] == "flagship"
    assert hard["complexity_score"] > simple["complexity_score"]


def test_route_request_batch_savings():
    res = route_request_batch(_sample_requests())
    assert res["requests_routed"] == 4
    assert res["total_routed_cost_usd"] < res["flagship_baseline_cost_usd"]
    assert res["savings_pct"] > 15.0
    assert res["tier_distribution"]["nano"] >= 1
    assert res["tier_distribution"]["flagship"] >= 1


def test_route_request_batch_budget_downgrade():
    res = route_request_batch(_sample_requests(), total_budget_usd=0.01)
    assert res["total_routed_cost_usd"] <= 0.02
    assert res["downgraded_for_budget"] >= 1
    assert res["quality_floor_violations"] >= 1


def test_compute_pareto_frontier_monotonic():
    res = compute_pareto_frontier(_sample_requests(), grid_steps=4)
    frontier = res["pareto_frontier"]
    assert res["pareto_count"] >= 1
    costs = [p["total_cost_usd"] for p in frontier]
    assert costs == sorted(costs)


def test_generate_routing_policy_and_dispatch():
    policy = handle_tool_call(
        "generate_routing_policy",
        {"monthly_budget_usd": 1200.0, "target_avg_quality": 0.9},
    )
    assert len(policy["complexity_rules"]) == 3
    assert len(policy["budget_guardrails"]) == 3
    assert policy["fallback_order"][0] == "flagship"


def test_quality_floor_forces_upgrade():
    reqs = [{"id": "q1", "input_tokens": 200, "expected_output_tokens": 100, "complexity": 0.1, "min_quality": 0.95}]
    res = route_request_batch(reqs)
    assert res["assignments"][0]["assigned_tier"] == "flagship"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        route_request_batch([])
    with pytest.raises(ValueError):
        compute_pareto_frontier([])
    with pytest.raises(ValueError):
        generate_routing_policy(0)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
