"""Unit tests for eval-rubric-calib plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calibrate_against_human,
    detect_score_drift,
    handle_tool_call,
    measure_position_bias,
    measure_verbosity_bias,
)
from src.eval_rubric_calib import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-eval-rubric-calib"
    assert {t["name"] for t in TOOL_SPEC} == {
        "measure_position_bias",
        "measure_verbosity_bias",
        "calibrate_against_human",
        "detect_score_drift",
    }


def test_measure_position_bias_detects_first_slot_bias():
    pairs = [
        {"id": "1", "orig": "a", "swapped": "a"},
        {"id": "2", "orig": "a", "swapped": "a"},
        {"id": "3", "orig": "a", "swapped": "b"},
        {"id": "4", "orig": "tie", "swapped": "tie"},
    ]
    res = measure_position_bias(pairs)
    assert res["consistency_rate"] == 0.5
    assert res["first_slot_bias_count"] == 2
    assert res["bias_severity"] == "high"


def test_measure_verbosity_bias():
    comps = [
        {"len_a": 500, "len_b": 100, "winner": "a", "human_winner": "b"},
        {"len_a": 100, "len_b": 450, "winner": "b", "human_winner": "a"},
        {"len_a": 600, "len_b": 200, "winner": "a", "human_winner": "a"},
        {"len_a": 120, "len_b": 400, "winner": "b", "human_winner": "b"},
    ]
    res = measure_verbosity_bias(comps)
    assert res["verbosity_bias_detected"] is True
    assert res["longer_win_rate"] == 1.0
    assert res["human_disagreements_favoring_longer"] == 2


def test_calibrate_against_human():
    judge = [2.0, 3.0, 4.0, 5.0]
    human = [1.0, 2.0, 3.0, 4.0]
    res = calibrate_against_human(judge, human)
    assert res["mae"] == 1.0
    assert res["mean_bias"] == 1.0
    assert res["bias_direction"] == "lenient"
    assert res["pearson_r"] == 1.0
    assert res["calibration_fit"]["intercept"] == -1.0


def test_detect_score_drift():
    stable = detect_score_drift([1, 2, 3, 4], [1.1, 2.0, 3.0, 4.1], max_mean_shift=0.25)
    assert stable["drift_detected"] is False
    drifted = detect_score_drift([1, 2, 3, 4], [2.5, 3.5, 4.5, 5.5], max_mean_shift=0.25)
    assert drifted["drift_detected"] is True
    assert drifted["verdict"] == "recalibrate"


def test_validation_errors():
    with pytest.raises(ValueError, match="equal-length"):
        calibrate_against_human([1.0], [1.0, 2.0])
    with pytest.raises(ValueError, match="non-empty"):
        measure_position_bias([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_balanced():
    res = handle_tool_call("calibrate_against_human", {"judge_scores": [1, 2, 3], "human_scores": [1, 2, 3]})
    assert res["bias_direction"] == "balanced"


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"pairs": [{"id": "1", "orig": "a", "swapped": "b"}]})
    assert main(["--tool", "measure_position_bias", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["consistency_rate"] == 1.0
