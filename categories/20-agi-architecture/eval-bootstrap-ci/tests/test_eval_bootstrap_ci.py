"""Unit tests for eval-bootstrap-ci."""

from __future__ import annotations

import pytest

from src.eval_bootstrap_ci import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_score_vectors,
    compute_effect_size,
    handle_tool_call,
    paired_bootstrap_ci,
    permutation_significance,
)


A_WEAK = [0.40, 0.45, 0.35, 0.50, 0.42, 0.38, 0.44, 0.46, 0.41, 0.39]
B_STRONG = [0.78, 0.82, 0.72, 0.85, 0.79, 0.75, 0.80, 0.84, 0.76, 0.81]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-bootstrap-ci"
    assert len(TOOL_SPEC) == 4


def test_paired_bootstrap_ci_deterministic() -> None:
    r1 = paired_bootstrap_ci(A_WEAK, B_STRONG, samples=400, seed=7)
    r2 = paired_bootstrap_ci(A_WEAK, B_STRONG, samples=400, seed=7)
    assert r1 == r2
    assert r1["excludes_zero"] is True
    assert r1["ci_low"] > 0.0


def test_permutation_significance_strong_vs_tie() -> None:
    sig = permutation_significance(A_WEAK, B_STRONG, permutations=500, seed=11)
    assert sig["significant"] is True
    assert sig["p_value"] < 0.05

    tie = permutation_significance(A_WEAK, A_WEAK, permutations=200, seed=11)
    assert tie["significant"] is False
    assert tie["p_value"] == 1.0


def test_compute_effect_size_large() -> None:
    res = compute_effect_size(A_WEAK, B_STRONG)
    assert res["effect_band"] == "large"
    assert res["b_wins"] == 10
    assert res["a_wins"] == 0


def test_compare_score_vectors_verdict() -> None:
    res = compare_score_vectors(A_WEAK, B_STRONG, samples=400, seed=3)
    assert res["verdict"] == "model_b_wins"
    rev = compare_score_vectors(B_STRONG, A_WEAK, samples=400, seed=3)
    assert rev["verdict"] == "model_a_wins"


def test_inconclusive_when_identical() -> None:
    res = compare_score_vectors(A_WEAK, A_WEAK, samples=200)
    assert res["verdict"] == "no_significant_difference"


def test_invalid_vectors_raise() -> None:
    with pytest.raises(ValueError, match="at least 2"):
        paired_bootstrap_ci([0.5], [0.6])
    with pytest.raises(ValueError, match="identical length"):
        compute_effect_size([0.5, 0.6], [0.5, 0.6, 0.7])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("compute_effect_size", {"scores_a": A_WEAK, "scores_b": B_STRONG})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["effect_band"] == "large"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
