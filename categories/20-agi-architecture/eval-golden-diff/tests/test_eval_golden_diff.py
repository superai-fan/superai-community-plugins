"""Unit tests for eval-golden-diff."""

from __future__ import annotations

import pytest

from src.eval_golden_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_golden_sets,
    handle_tool_call,
    measure_label_drift,
    render_changelog_md,
    score_comparability,
)


DS_V1 = [
    {"id": "q1", "input": "Is 2+2=4?", "expected": "yes"},
    {"id": "q2", "input": "Is sky green?", "expected": "no"},
    {"id": "q3", "input": "Capital of FR?", "expected": "paris"},
    {"id": "q4", "input": "Old question", "expected": "no"},
]

DS_V2_MINOR = [
    {"id": "q1", "input": "Is 2+2=4?", "expected": "yes"},
    {"id": "q2", "input": "Is sky green?", "expected": "no"},
    {"id": "q3", "input": "Capital of FR?", "expected": "paris"},
    {"id": "q4", "input": "Old question", "expected": "no"},
]

DS_V2_MAJOR = [
    {"id": "q1", "input": "Is 2+2=4?", "expected": "yes"},
    {"id": "q2", "input": "Is the sky green?", "expected": "maybe"},
    {"id": "q5", "input": "New A", "expected": "yes"},
    {"id": "q6", "input": "New B", "expected": "yes"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-golden-diff"
    assert len(TOOL_SPEC) == 4


def test_diff_golden_sets_all_buckets() -> None:
    res = diff_golden_sets(DS_V1, DS_V2_MAJOR)
    assert res["added_ids"] == ["q5", "q6"]
    assert res["removed_ids"] == ["q3", "q4"]
    assert res["relabeled_count"] == 1
    assert res["prompt_edited_ids"] == ["q2"]
    assert res["unchanged_count"] == 1


def test_measure_label_drift_tvd() -> None:
    stable = measure_label_drift(DS_V1, DS_V2_MINOR)
    assert stable["tvd"] == 0.0
    assert stable["drift_band"] == "stable"

    drifted = measure_label_drift(DS_V1, DS_V2_MAJOR)
    assert drifted["tvd"] > 0.25
    assert drifted["drift_band"] == "severe_drift"


def test_score_comparability_levels() -> None:
    assert score_comparability(DS_V1, DS_V2_MINOR)["verdict"] == "directly_comparable"
    assert score_comparability(DS_V1, DS_V2_MAJOR)["verdict"] == "rerun_baseline_required"


def test_render_changelog_md() -> None:
    res = render_changelog_md(DS_V1, DS_V2_MAJOR, version_v1="1.0", version_v2="2.0")
    assert "1.0 -> 2.0" in res["markdown"]
    assert "Relabeled Cases" in res["markdown"]


def test_duplicate_id_raises() -> None:
    with pytest.raises(ValueError, match="duplicate id"):
        diff_golden_sets([{"id": "dup"}, {"id": "dup"}], DS_V1)


def test_empty_dataset_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        diff_golden_sets([], DS_V1)


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("score_comparability", {"dataset_v1": DS_V1, "dataset_v2": DS_V2_MINOR})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["verdict"] == "directly_comparable"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
