"""Unit tests for prompt-diff-abtest plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_ab_binary,
    analyze_ab_scores,
    diff_prompts,
    estimate_sample_size,
    handle_tool_call,
)
from src.prompt_diff_abtest import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-diff-abtest"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_prompts",
        "analyze_ab_binary",
        "analyze_ab_scores",
        "estimate_sample_size",
    }


def test_diff_prompts_detects_vars_and_constraints():
    a = "# Role\nAnswer {question} clearly."
    b = "# Role\n# Constraints\nAnswer {{question}} using {{context}}. You must never guess."
    res = diff_prompts(a, b)
    assert res["variables_shared"] == ["question"]
    assert res["variables_added"] == ["context"]
    assert res["constraint_markers_delta"] >= 2
    assert res["token_delta"] > 0
    assert res["warnings"]


def test_analyze_ab_binary_significant_and_tie():
    a = [False] * 15 + [True] * 5
    b = [True] * 18 + [False] * 2
    res = analyze_ab_binary(a, b)
    assert res["significant"] is True
    assert res["winner"] == "b"
    assert res["absolute_lift"] > 0

    tie = analyze_ab_binary([True, False, True, False], [True, False, True, False])
    assert tie["significant"] is False
    assert tie["winner"] == "tie"
    assert tie["p_value_approx"] == 1.0


def test_analyze_ab_scores_welch_and_bootstrap():
    sa = [0.40, 0.42, 0.38, 0.45, 0.41, 0.39, 0.44, 0.40]
    sb = [0.80, 0.85, 0.78, 0.82, 0.84, 0.79, 0.83, 0.81]
    res = analyze_ab_scores(sa, sb, bootstrap_rounds=200, seed=7)
    assert res["significant"] is True
    assert res["winner"] == "b"
    assert res["cohens_d"] > 2.0
    assert res["paired_bootstrap_ci"] is not None
    assert res["paired_bootstrap_ci"][0] > 0


def test_analyze_ab_scores_unpaired_omits_bootstrap():
    res = analyze_ab_scores([1.0, 2.0, 3.0], [1.1, 2.1], bootstrap_rounds=100)
    assert res["paired_bootstrap_ci"] is None


def test_estimate_sample_size_scales_with_mde():
    small_mde = estimate_sample_size(0.5, 0.05)
    large_mde = estimate_sample_size(0.5, 0.15)
    assert small_mde["samples_per_variant"] > large_mde["samples_per_variant"]
    assert small_mde["total_samples"] == small_mde["samples_per_variant"] * 2


def test_validation_errors():
    with pytest.raises(ValueError, match="equal length"):
        analyze_ab_binary([True], [True, False])
    with pytest.raises(ValueError, match="at least 2"):
        analyze_ab_scores([1.0], [2.0])
    with pytest.raises(ValueError, match="baseline_rate"):
        estimate_sample_size(1.2, 0.1)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid", {})


def test_handle_tool_call_and_cli(capsys):
    res = handle_tool_call("diff_prompts", {"prompt_a": "Hi {{x}}", "prompt_b": "Hello {{x}}"})
    assert res["variables_shared"] == ["x"]
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"baseline_rate": 0.6, "mde": 0.1})
    assert main(["--tool", "estimate_sample_size", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["samples_per_variant"] > 0
