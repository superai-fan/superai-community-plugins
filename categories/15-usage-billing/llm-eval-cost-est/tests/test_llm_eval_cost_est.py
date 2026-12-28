"""Unit tests for llm-eval-cost-est."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    annualize_ci_eval_budget,
    compare_judge_strategies,
    estimate_eval_sweep_cost,
    handle_tool_call,
    plan_budget_constrained_eval,
)
from src.llm_eval_cost_est import main

SAMPLE_MODELS = [
    {"model_id": "flash", "input_per_1m": 0.25, "output_per_1m": 1.0},
    {"model_id": "std", "input_per_1m": 2.0, "output_per_1m": 8.0},
    {"model_id": "flagship", "input_per_1m": 5.0, "output_per_1m": 15.0},
]


def test_estimate_eval_sweep_cost_basic() -> None:
    res = estimate_eval_sweep_cost(prompt_count=100, models=SAMPLE_MODELS, samples_per_prompt=3, judge_mode="pointwise")
    assert res["plugin_id"] == PLUGIN_ID
    assert res["sweep"]["total_generation_calls"] == 900
    assert res["sweep"]["total_judge_calls"] == 900
    assert res["total_cost_usd"] == pytest.approx(res["generation_cost_usd"] + res["judge_cost_usd"], abs=1e-3)


def test_estimate_eval_sweep_discounts_reduce_cost() -> None:
    base = estimate_eval_sweep_cost(
        prompt_count=200,
        models=SAMPLE_MODELS,
        avg_prompt_tokens=1500,
        shared_prefix_tokens=1000,
    )
    disc = estimate_eval_sweep_cost(
        prompt_count=200,
        models=SAMPLE_MODELS,
        avg_prompt_tokens=1500,
        shared_prefix_tokens=1000,
        cache_discount_pct=90.0,
        batch_discount_pct=50.0,
    )
    assert disc["total_cost_usd"] < base["total_cost_usd"] * 0.55


def test_compare_judge_strategies_call_counts() -> None:
    res = compare_judge_strategies(prompt_count=50, models=SAMPLE_MODELS, samples_per_prompt=2)
    by_mode = {s["judge_mode"]: s for s in res["strategies"]}
    assert by_mode["none"]["total_judge_calls"] == 0
    assert by_mode["pointwise"]["total_judge_calls"] == 300
    assert by_mode["pairwise_vs_baseline"]["total_judge_calls"] == 200
    assert by_mode["round_robin_pairwise"]["total_judge_calls"] == 300


def test_plan_budget_constrained_eval() -> None:
    res = plan_budget_constrained_eval(budget_usd=50.0, models=SAMPLE_MODELS, samples_per_prompt=1)
    assert res["max_feasible_prompts"] > 100
    assert res["estimated_spend_usd"] <= 50.0
    assert res["remaining_budget_usd"] >= 0.0


def test_annualize_ci_eval_budget() -> None:
    res = annualize_ci_eval_budget(single_run_cost_usd=2.5, runs_per_week=20.0, nightly_full_multiplier=4.0, nightly_runs_per_week=5.0)
    assert res["weekly_pr_cost_usd"] == pytest.approx(50.0)
    assert res["weekly_nightly_cost_usd"] == pytest.approx(50.0)
    assert res["annual_projected_usd"] == pytest.approx(5200.0)


def test_zero_judge_mode_costs_zero() -> None:
    res = estimate_eval_sweep_cost(prompt_count=10, models=[SAMPLE_MODELS[0]], judge_mode="none")
    assert res["judge_cost_usd"] == 0.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="judge_mode"):
        estimate_eval_sweep_cost(prompt_count=10, models=SAMPLE_MODELS, judge_mode="bad")
    with pytest.raises(ValueError, match="non-empty"):
        estimate_eval_sweep_cost(prompt_count=10, models=[])
    with pytest.raises(ValueError, match="Duplicate"):
        estimate_eval_sweep_cost(prompt_count=10, models=[SAMPLE_MODELS[0], SAMPLE_MODELS[0]])
    with pytest.raises(ValueError, match="positive integer"):
        estimate_eval_sweep_cost(prompt_count=0, models=SAMPLE_MODELS)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("estimate_eval_sweep_cost", {"prompt_count": 20, "models": SAMPLE_MODELS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
