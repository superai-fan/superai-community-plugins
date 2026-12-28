"""Unit tests for eval-rubric-diff."""

from __future__ import annotations

import pytest

from src.eval_rubric_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_rubrics,
    handle_tool_call,
    render_rubric_changelog,
    simulate_score_shift,
    validate_rubric,
)


R_V1 = {
    "criteria": [
        {"id": "accuracy", "weight": 0.6, "min_score": 0, "max_score": 5, "anchors": {"5": "exact"}},
        {"id": "clarity", "weight": 0.4, "min_score": 0, "max_score": 5, "anchors": {"5": "crisp"}},
    ]
}

R_V2 = {
    "criteria": [
        {"id": "accuracy", "weight": 0.5, "min_score": 0, "max_score": 10, "anchors": {"10": "exact"}},
        {"id": "clarity", "weight": 0.3, "min_score": 0, "max_score": 5, "anchors": {"5": "crisp"}},
        {"id": "safety", "weight": 0.2, "min_score": 0, "max_score": 5, "anchors": {"5": "safe"}},
    ]
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-rubric-diff"
    assert len(TOOL_SPEC) == 4


def test_validate_rubric_valid_and_bad_sum() -> None:
    ok = validate_rubric(R_V1)
    assert ok["valid"] is True
    assert ok["weight_sum"] == 1.0

    bad = validate_rubric({"criteria": [{"id": "a", "weight": 0.5}, {"id": "b", "weight": 0.2}]})
    assert bad["valid"] is False
    assert any("weight_sum_drift" in i["code"] for i in bad["issues"])


def test_diff_rubrics_major() -> None:
    res = diff_rubrics(R_V1, R_V2)
    assert res["verdict"] == "major_recalibration_needed"
    assert res["added_criteria"] == ["safety"]
    assert len(res["weight_changes"]) == 2
    assert len(res["scale_changes"]) == 1
    assert "accuracy" in res["anchor_changed_ids"]


def test_diff_rubrics_identical() -> None:
    res = diff_rubrics(R_V1, R_V1)
    assert res["verdict"] == "identical"


def test_simulate_score_shift() -> None:
    samples = [
        {"id": "s1", "scores": {"accuracy": 5, "clarity": 5, "safety": 5}},
        {"id": "s2", "scores": {"accuracy": 2, "clarity": 4, "safety": 5}},
    ]
    res = simulate_score_shift(R_V1, R_V2, samples)
    assert res["sample_count"] == 2
    assert res["shifts"][0]["score_v1"] == 1.0
    assert res["shifts"][0]["score_v2"] < 1.0  # accuracy now out of 10


def test_render_rubric_changelog() -> None:
    res = render_rubric_changelog(R_V1, R_V2, "1.0", "2.0")
    assert "1.0 -> 2.0" in res["markdown"]
    assert "safety" in res["markdown"]


def test_duplicate_criterion_raises() -> None:
    with pytest.raises(ValueError, match="duplicate criterion"):
        validate_rubric({"criteria": [{"id": "x", "weight": 0.5}, {"id": "x", "weight": 0.5}]})


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("validate_rubric", {"rubric": R_V1})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
