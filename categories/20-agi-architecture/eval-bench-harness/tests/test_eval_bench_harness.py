"""Unit tests for eval-bench-harness plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    agreement_and_regression,
    estimate_pass_at_k,
    handle_tool_call,
    rank_pairwise,
    score_responses,
)
from src.eval_bench_harness import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-eval-bench-harness"
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_responses",
        "estimate_pass_at_k",
        "rank_pairwise",
        "agreement_and_regression",
    }


def test_score_responses_multi_rubric_and_categories():
    cases = [
        {
            "id": "c1",
            "category": "reasoning",
            "output": "Final answer is 42 because safety and clarity both matter.",
            "checks": [
                {"type": "contains", "expected": "42", "weight": 2},
                {"type": "keyword_ratio", "keywords": ["safety", "clarity", "latency"], "weight": 1},
                {"type": "numeric_range", "min_value": 40, "max_value": 45, "weight": 1},
                {"type": "not_contains", "expected": "hallucination", "weight": 1},
            ],
        },
        {
            "id": "c2",
            "category": "format",
            "output": "plain text",
            "checks": [
                {"type": "exact", "expected": "json output", "weight": 1},
                {"type": "length_bounds", "min_length": 20, "weight": 1},
            ],
        },
    ]
    res = score_responses(cases, pass_threshold=0.75)
    assert res["total_cases"] == 2
    assert res["passed_cases"] == 1
    assert res["results"][0]["passed"] is True
    assert res["results"][1]["passed"] is False
    assert set(res["category_breakdown"].keys()) == {"reasoning", "format"}


def test_score_responses_json_schema_validation():
    schema = {
        "type": "object",
        "required": ["verdict", "confidence"],
        "properties": {
            "verdict": {"type": "string", "enum": ["pass", "fail"]},
            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "tags": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        },
        "additionalProperties": False,
    }
    cases = [
        {"id": "ok", "output": json.dumps({"verdict": "pass", "confidence": 0.9, "tags": ["ok"]}), "checks": [{"type": "json_schema", "schema": schema}]},
        {"id": "bad", "output": json.dumps({"verdict": "maybe", "confidence": 2.0, "extra": True}), "checks": [{"type": "json_schema", "schema": schema}]},
    ]
    res = score_responses(cases, pass_threshold=1.0)
    assert res["results"][0]["passed"] is True
    assert res["results"][1]["passed"] is False
    assert "not in enum" in res["results"][1]["checks"][0]["reason"]


def test_score_responses_regex_and_invalid_regex():
    cases = [
        {
            "id": "r1",
            "output": "Ticket ID: AG-2048 resolved",
            "checks": [
                {"type": "regex", "pattern": r"AG-\d{4}"},
                {"type": "regex", "pattern": r"[unclosed"},
            ],
        }
    ]
    res = score_responses(cases, pass_threshold=0.5)
    assert res["results"][0]["checks"][0]["score"] == 1.0
    assert res["results"][0]["checks"][1]["score"] == 0.0
    assert "invalid regex" in res["results"][0]["checks"][1]["reason"]


def test_estimate_pass_at_k_exact_and_edge_cases():
    tasks = [
        {"id": "t1", "n": 10, "c": 0},
        {"id": "t2", "n": 10, "c": 10},
        {"id": "t3", "n": 5, "c": 2},
    ]
    res = estimate_pass_at_k(tasks, k_values=[1, 2, 4])
    assert res["tasks"][0]["scores"]["pass@1"] == 0.0
    assert res["tasks"][1]["scores"]["pass@4"] == 1.0
    # For n=5, c=2, k=2: 1 - C(3,2)/C(5,2) = 1 - 3/10 = 0.7
    assert res["tasks"][2]["scores"]["pass@2"] == 0.7
    assert res["tasks"][2]["scores"]["pass@4"] == 1.0
    assert res["macro_pass_at_k"]["pass@1"] is not None
    assert 0.0 <= res["overall_wilson_ci"][0] <= res["overall_wilson_ci"][1] <= 1.0


def test_rank_pairwise_elo_and_bradley_terry():
    matches = [
        {"a": "alpha", "b": "beta", "winner": "a"},
        {"a": "alpha", "b": "beta", "winner": "a"},
        {"a": "alpha", "b": "gamma", "winner": "a"},
        {"a": "beta", "b": "gamma", "winner": "a"},
        {"a": "beta", "b": "gamma", "winner": "tie"},
    ]
    res = rank_pairwise(matches, seed=7)
    order = [row["model"] for row in res["leaderboard"]]
    assert order == ["alpha", "beta", "gamma"]
    assert res["tie_rate"] == 0.2
    assert res["condorcet_cycles"] == []
    assert res["win_rate_matrix"]["alpha"]["beta"] == 1.0


def test_rank_pairwise_detects_condorcet_cycle():
    matches = [
        {"a": "m1", "b": "m2", "winner": "a"},
        {"a": "m2", "b": "m3", "winner": "a"},
        {"a": "m3", "b": "m1", "winner": "a"},
    ]
    res = rank_pairwise(matches)
    assert len(res["condorcet_cycles"]) == 1


def test_agreement_cohens_kappa_bands():
    res = agreement_and_regression(
        rater_a=["yes", "yes", "no", "no", "yes", "no"],
        rater_b=["yes", "yes", "no", "no", "yes", "no"],
    )
    assert res["agreement"]["cohens_kappa"] == 1.0
    assert res["agreement"]["interpretation"] == "almost_perfect"

    res2 = agreement_and_regression(
        rater_a=["a", "a", "b", "b"],
        rater_b=["a", "b", "b", "a"],
    )
    assert res2["agreement"]["cohens_kappa"] == 0.0
    assert res2["agreement"]["interpretation"] == "slight"


def test_regression_diff_and_mcnemar():
    baseline = [
        {"id": "1", "passed": True, "score": 0.9},
        {"id": "2", "passed": True, "score": 0.8},
        {"id": "3", "passed": False, "score": 0.3},
        {"id": "4", "passed": False, "score": 0.4},
    ]
    candidate = [
        {"id": "1", "passed": False, "score": 0.5},
        {"id": "2", "passed": True, "score": 0.9},
        {"id": "3", "passed": True, "score": 0.8},
        {"id": "4", "passed": True, "score": 0.85},
    ]
    res = agreement_and_regression(baseline_results=baseline, candidate_results=candidate, max_regression_rate=0.1)
    reg = res["regression"]
    assert reg["regression_count"] == 1
    assert reg["improvement_count"] == 2
    assert reg["verdict"] == "fail"
    assert reg["mean_score_delta"] > 0


def test_handle_tool_call_errors_and_cli(capsys):
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="together"):
        agreement_and_regression(rater_a=["a"])
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"tasks": [{"id": "x", "n": 4, "c": 2}], "k_values": [1, 2]})
    assert main(["--tool", "estimate_pass_at_k", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["macro_pass_at_k"]["pass@1"] == 0.5
