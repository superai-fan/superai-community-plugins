"""Unit tests for eval-slice-report."""

from __future__ import annotations

import pytest

from src.eval_slice_report import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_runs_sliced,
    detect_simpson_paradox,
    find_worst_groups,
    handle_tool_call,
    slice_metrics,
)


RECORDS = [
    {"category": "math", "language": "en", "difficulty": "easy", "passed": True},
    {"category": "math", "language": "en", "difficulty": "hard", "passed": True},
    {"category": "code", "language": "zh", "difficulty": "hard", "passed": False},
    {"category": "code", "language": "zh", "difficulty": "hard", "passed": False},
    {"category": "qa", "language": "en", "difficulty": "easy", "score": 0.9},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-slice-report"
    assert len(TOOL_SPEC) == 4


def test_slice_metrics_by_category() -> None:
    res = slice_metrics(RECORDS, slice_by="category")
    assert res["total_records"] == 5
    assert res["overall_pass_rate"] == 0.6
    assert res["worst_slice"] == "code"
    assert res["equity_spread"] == 1.0


def test_find_worst_groups_filters_small_samples() -> None:
    res = find_worst_groups(RECORDS, dimensions=["category", "language", "difficulty"], min_samples=2, top_k=3)
    assert res["worst_groups"][0]["group"] in ("code", "zh")
    assert res["worst_groups"][0]["pass_rate"] == 0.0


def test_compare_runs_sliced_detects_regression() -> None:
    base = [
        {"category": "math", "passed": True},
        {"category": "math", "passed": True},
        {"category": "code", "passed": True},
        {"category": "code", "passed": True},
    ]
    cand = [
        {"category": "math", "passed": True},
        {"category": "math", "passed": True},
        {"category": "code", "passed": False},
        {"category": "code", "passed": True},
    ]
    res = compare_runs_sliced(base, cand, slice_by="category", regression_threshold=-0.1)
    assert res["overall_delta"] == -0.25
    assert res["regressed_slices"] == ["code"]


def test_detect_simpson_paradox_classic() -> None:
    # Candidate wins in BOTH easy and hard slices, yet loses overall due to mix shift.
    baseline = (
        [{"category": "easy", "passed": True}] * 8
        + [{"category": "easy", "passed": False}] * 2
        + [{"category": "hard", "passed": True}] * 1
        + [{"category": "hard", "passed": False}] * 1
    )
    candidate = (
        [{"category": "easy", "passed": True}] * 2
        + [{"category": "hard", "passed": True}] * 6
        + [{"category": "hard", "passed": False}] * 4
    )
    res = detect_simpson_paradox(baseline, candidate, slice_by="category")
    assert res["overall_delta"] < 0
    assert res["paradox_detected"] is True
    assert res["all_slices_reversed"] is True


def test_wilson_ci_bounds() -> None:
    res = slice_metrics(RECORDS, slice_by="category")
    for sl in res["slices"]:
        assert 0.0 <= sl["ci_low"] <= sl["pass_rate"] <= sl["ci_high"] <= 1.0


def test_missing_passed_and_score_raises() -> None:
    with pytest.raises(ValueError, match="passed"):
        slice_metrics([{"category": "math"}])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("slice_metrics", {"records": RECORDS, "slice_by": "language"})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["slice_by"] == "language"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
