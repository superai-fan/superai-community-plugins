"""Unit tests for eval-metric-agg."""

from __future__ import annotations

import pytest

from src.eval_metric_agg import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_leaderboard,
    analyze_weight_sensitivity,
    bootstrap_rank_ci,
    handle_tool_call,
    normalize_metric_table,
)


MODELS = [
    {"name": "alpha", "scores": {"acc": 0.90, "f1": 0.88, "elo": 1240, "latency_ms": 180}},
    {"name": "beta", "scores": {"acc": 0.84, "f1": 0.85, "elo": 1190, "latency_ms": 110}},
    {"name": "gamma", "scores": {"acc": 0.78, "f1": 0.79, "elo": 1120, "latency_ms": 220}},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-metric-agg"
    assert len(TOOL_SPEC) == 4


def test_aggregate_leaderboard_minmax_and_inversion() -> None:
    res = aggregate_leaderboard(MODELS, lower_is_better=["latency_ms"], method="minmax")
    assert res["winner"] == "alpha"
    assert res["leaderboard"][0]["rank"] == 1
    assert res["leaderboard"][-1]["name"] == "gamma"


def test_normalize_metric_table_zscore_and_rank() -> None:
    z = normalize_metric_table(MODELS, lower_is_better=["latency_ms"], method="zscore")
    assert z["normalized_scores"]["beta"]["latency_ms"] > z["normalized_scores"]["gamma"]["latency_ms"]
    rk = normalize_metric_table(MODELS, lower_is_better=["latency_ms"], method="rank")
    assert rk["normalized_scores"]["alpha"]["acc"] == 1.0
    assert rk["normalized_scores"]["gamma"]["acc"] == 0.0


def test_bootstrap_rank_ci_deterministic() -> None:
    r1 = bootstrap_rank_ci(MODELS, lower_is_better=["latency_ms"], samples=150, seed=11)
    r2 = bootstrap_rank_ci(MODELS, lower_is_better=["latency_ms"], samples=150, seed=11)
    assert r1 == r2
    assert sum(m["win_prob_rank1"] for m in r1["models"]) == pytest.approx(1.0, abs=1e-3)


def test_analyze_weight_sensitivity_detects_flip() -> None:
    close = [
        {"name": "a", "scores": {"acc": 0.90, "speed": 100}},
        {"name": "b", "scores": {"acc": 0.80, "speed": 200}},
    ]
    res = analyze_weight_sensitivity(close, weights={"acc": 0.52, "speed": 0.48}, perturbation=0.3)
    assert res["winner_stable"] is False
    assert res["flip_count"] >= 1


def test_invalid_method_and_models_raise() -> None:
    with pytest.raises(ValueError, match="method must be"):
        aggregate_leaderboard(MODELS, method="bogus")
    with pytest.raises(ValueError, match="at least 2"):
        aggregate_leaderboard([MODELS[0]])


def test_missing_metric_handled_gracefully() -> None:
    partial = [
        {"name": "m1", "scores": {"acc": 0.9, "f1": 0.8}},
        {"name": "m2", "scores": {"acc": 0.7}},
    ]
    res = aggregate_leaderboard(partial)
    assert res["leaderboard"][0]["name"] == "m1"
    assert res["leaderboard"][1]["metric_coverage"] == "1/2"


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("aggregate_leaderboard", {"models": MODELS, "lower_is_better": ["latency_ms"]})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["winner"] == "alpha"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
