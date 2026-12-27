"""Unit tests for eval-conf-matrix."""

from __future__ import annotations

import pytest

from src.eval_conf_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    classification_report,
    handle_tool_call,
    measure_calibration,
    sweep_binary_threshold,
    top_confusion_pairs,
)


Y_TRUE = ["cat", "cat", "dog", "dog", "bird", "bird", "bird", "cat"]
Y_PRED = ["cat", "dog", "dog", "dog", "bird", "cat", "bird", "cat"]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-conf-matrix"
    assert len(TOOL_SPEC) == 4


def test_classification_report_multiclass() -> None:
    res = classification_report(Y_TRUE, Y_PRED)
    assert res["sample_count"] == 8
    assert res["accuracy"] == 0.75
    assert res["micro_f1"] == 0.75
    assert 0.0 < res["macro_f1"] < 1.0
    assert 0.0 < res["mcc"] <= 1.0
    assert res["confusion_matrix"]["cat"]["dog"] == 1


def test_classification_report_perfect() -> None:
    res = classification_report(["a", "b", "c"], ["a", "b", "c"])
    assert res["accuracy"] == 1.0
    assert res["macro_f1"] == 1.0
    assert res["mcc"] == 1.0


def test_measure_calibration_well_vs_bad() -> None:
    good = measure_calibration([1, 1, 0, 0], [0.95, 0.9, 0.1, 0.05], num_bins=4)
    bad = measure_calibration([1, 1, 0, 0], [0.05, 0.1, 0.9, 0.95], num_bins=4)
    assert good["brier_score"] < bad["brier_score"]
    assert good["ece"] < bad["ece"]


def test_sweep_binary_threshold_picks_best() -> None:
    res = sweep_binary_threshold([0, 0, 1, 1, 1], [0.1, 0.25, 0.4, 0.7, 0.9], thresholds=[0.3, 0.5, 0.8])
    assert res["best_threshold"] == 0.3
    assert res["best_point"]["f1"] == 1.0


def test_top_confusion_pairs() -> None:
    res = top_confusion_pairs(Y_TRUE, Y_PRED, top_k=3)
    assert res["total_errors"] == 2
    assert res["error_rate"] == 0.25


def test_mismatched_lengths_raises() -> None:
    with pytest.raises(ValueError, match="identical length"):
        classification_report(["a", "b"], ["a"])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("classification_report", {"y_true": Y_TRUE, "y_pred": Y_PRED})
    assert res["plugin_id"] == PLUGIN_ID
    assert "macro_f1" in res
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
