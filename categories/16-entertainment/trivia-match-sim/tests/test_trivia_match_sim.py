"""Unit tests for trivia-match-sim."""

import pytest

from src.trivia_match_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_lifeline_impact,
    handle_tool_call,
    model_survival_curve,
    simulate_tournament,
    tune_difficulty_curve,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-trivia-match-sim"
    assert {t["name"] for t in TOOL_SPEC} == {
        "model_survival_curve",
        "simulate_tournament",
        "tune_difficulty_curve",
        "compare_lifeline_impact",
    }


def test_model_survival_curve_exact_product() -> None:
    res = model_survival_curve([0.9, 0.8, 0.5], round_rewards=[100, 200, 500], safe_havens=[1])
    assert res["final_clear_rate"] == pytest.approx(0.36, abs=0.001)
    assert res["rounds"] == 3
    assert res["curve"][0]["is_safe_haven"] is True
    assert res["expected_reward"] > 100.0


def test_model_survival_curve_warnings() -> None:
    res = model_survival_curve([0.95, 0.50, 0.85])
    assert any("Steep cliff" in w for w in res["warnings"])
    assert any("easier" in w for w in res["warnings"])


def test_simulate_tournament_deterministic() -> None:
    probs = [0.9, 0.8, 0.7, 0.6]
    s1 = simulate_tournament(probs, players=500, lives=1, seed=99)
    s2 = simulate_tournament(probs, players=500, lives=1, seed=99)
    assert s1 == s2
    assert sum(s1["eliminations_by_round"].values()) + s1["winners"] == 500
    assert s1["score_percentiles"]["p10"] <= s1["score_percentiles"]["p90"]


def test_simulate_extra_life_and_skip_raise_clear_rate() -> None:
    probs = [0.85, 0.75, 0.65, 0.55]
    base = simulate_tournament(probs, players=800, lives=1, seed=42)
    boosted = simulate_tournament(probs, players=800, lives=2, skip_count=1, seed=42)
    assert boosted["clear_rate"] > base["clear_rate"]
    assert boosted["avg_rounds_cleared"] > base["avg_rounds_cleared"]


def test_tune_difficulty_curve_hits_target() -> None:
    for shape in ("linear", "exponential", "s_curve"):
        res = tune_difficulty_curve(rounds=8, target_clear_rate=0.15, opening_prob=0.95, shape=shape)
        assert abs(res["achieved_clear_rate"] - 0.15) < 0.01
        assert res["pass_probs"][0] >= res["pass_probs"][-1]


def test_compare_lifeline_impact_uplift() -> None:
    res = compare_lifeline_impact([0.85, 0.75, 0.65, 0.55, 0.5], players=600, seed=7)
    by_name = {row["scenario"]: row for row in res["scenarios"]}
    assert by_name["baseline"]["clear_rate_delta"] == 0.0
    assert by_name["combo_50_and_skip"]["clear_rate"] > by_name["baseline"]["clear_rate"]
    assert by_name["one_extra_life"]["clear_rate"] > by_name["baseline"]["clear_rate"]


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("tune_difficulty_curve", {"rounds": 5, "target_clear_rate": 0.2})
    assert len(out["pass_probs"]) == 5
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("no_such_tool", {})
    with pytest.raises(ValueError, match="probability"):
        model_survival_curve([1.2, 0.5])
    with pytest.raises(ValueError, match="rounds"):
        tune_difficulty_curve(rounds=1, target_clear_rate=0.2)
