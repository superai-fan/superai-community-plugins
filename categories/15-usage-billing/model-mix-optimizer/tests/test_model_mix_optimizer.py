"""Unit tests for model-mix-optimizer."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_portfolio,
    handle_tool_call,
    recommend_model_downgrades,
    solve_model_portfolio,
    sweep_budget_quality_curve,
)
from src.model_mix_optimizer import main


def _tasks() -> list[dict]:
    return [
        {"id": "classify", "monthly_requests": 100_000, "avg_input_tokens": 300, "avg_output_tokens": 20, "weight": 1.0, "max_p95_ms": 500},
        {"id": "reason", "monthly_requests": 10_000, "avg_input_tokens": 2000, "avg_output_tokens": 800, "weight": 3.0, "max_p95_ms": 1500},
    ]


def _models() -> list[dict]:
    return [
        {"name": "mini", "input_per_1m": 0.2, "output_per_1m": 0.8, "quality": 0.80, "p95_ms": 250},
        {"name": "mid", "input_per_1m": 1.0, "output_per_1m": 4.0, "quality": 0.89, "p95_ms": 600},
        {"name": "pro", "input_per_1m": 4.0, "output_per_1m": 16.0, "quality": 0.96, "p95_ms": 1100},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-model-mix-optimizer"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "solve_model_portfolio",
        "evaluate_portfolio",
        "sweep_budget_quality_curve",
        "recommend_model_downgrades",
    }


def test_solve_model_portfolio_respects_budget_and_latency():
    sol = solve_model_portfolio(_tasks(), _models(), monthly_budget_usd=250.0)
    assert sol["within_budget"] is True
    assert sol["assignments"]["classify"] == "mini"
    assert sol["assignments"]["reason"] == "pro"
    assert sol["evaluation"]["latency_violations"] == 0


def test_solve_tight_budget_stays_cheapest():
    sol = solve_model_portfolio(_tasks(), _models(), monthly_budget_usd=20.0)
    assert sol["assignments"]["classify"] == "mini"
    assert sol["assignments"]["reason"] == "mini"


def test_evaluate_portfolio_flags_latency_violation():
    res = evaluate_portfolio(_tasks(), _models(), {"classify": "pro", "reason": "pro"})
    assert res["latency_violations"] == 1


def test_sweep_budget_quality_curve_monotonic():
    res = sweep_budget_quality_curve(_tasks(), _models(), [20, 100, 300])
    qs = [p["weighted_quality"] for p in res["points"]]
    assert qs == sorted(qs)


def test_recommend_model_downgrades_and_dispatch():
    res = handle_tool_call("recommend_model_downgrades", {"tasks": _tasks(), "models": _models()})
    assert res["downgrade_count"] >= 1
    assert res["recommendations"][0]["monthly_savings_usd"] > 0


def test_quality_override_per_task():
    tasks = [{"id": "t1", "monthly_requests": 1000, "avg_input_tokens": 1000, "avg_output_tokens": 100, "quality_by_model": {"mini": 0.99, "pro": 0.90}}]
    sol = solve_model_portfolio(tasks, _models(), monthly_budget_usd=100.0)
    assert sol["assignments"]["t1"] == "mini"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        solve_model_portfolio([], _models(), 100)
    with pytest.raises(ValueError):
        evaluate_portfolio(_tasks(), _models(), {"classify": "nonexistent", "reason": "mini"})
    with pytest.raises(ValueError):
        sweep_budget_quality_curve(_tasks(), _models(), [])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
