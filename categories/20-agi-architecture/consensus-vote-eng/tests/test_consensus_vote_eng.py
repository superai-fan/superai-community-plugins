"""Unit tests for consensus-vote-eng plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    measure_calibration,
    ranked_choice_consensus,
    self_consistency_cluster,
    weighted_majority_vote,
)
from src.consensus_vote_eng import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-consensus-vote-eng"
    assert {t["name"] for t in TOOL_SPEC} == {
        "weighted_majority_vote",
        "ranked_choice_consensus",
        "self_consistency_cluster",
        "measure_calibration",
    }


def test_weighted_majority_vote_confidence_flips_tie():
    votes = [
        {"model": "m1", "answer": "A", "weight": 1.0, "confidence": 0.9},
        {"model": "m2", "answer": "B", "weight": 1.0, "confidence": 0.3},
    ]
    res = weighted_majority_vote(votes, use_confidence=True)
    assert res["winner"] == "A"
    assert res["winner_share"] == 0.75
    assert res["entropy_bits"] > 0


def test_ranked_choice_borda_and_condorcet():
    ballots = [
        {"voter": "v1", "ranking": ["A", "B", "C"]},
        {"voter": "v2", "ranking": ["A", "C", "B"]},
        {"voter": "v3", "ranking": ["B", "A", "C"]},
    ]
    res = ranked_choice_consensus(ballots)
    assert res["borda_winner"] == "A"
    assert res["condorcet_winner"] == "A"
    assert res["condorcet_cycle_or_tie"] is False


def test_ranked_choice_condorcet_cycle():
    ballots = [
        {"voter": "1", "ranking": ["A", "B", "C"]},
        {"voter": "2", "ranking": ["B", "C", "A"]},
        {"voter": "3", "ranking": ["C", "A", "B"]},
    ]
    res = ranked_choice_consensus(ballots)
    assert res["condorcet_winner"] is None
    assert res["condorcet_cycle_or_tie"] is True


def test_self_consistency_cluster():
    samples = [
        "The release passed all checks",
        "All checks passed for the release",
        "Server returned timeout error",
    ]
    res = self_consistency_cluster(samples, similarity_threshold=0.6)
    assert res["cluster_count"] == 2
    assert res["clusters"][0]["size"] == 2
    assert res["consensus_ratio"] == round(2 / 3, 4)


def test_measure_calibration_well_and_poorly_calibrated():
    good = [{"confidence": 0.9, "correct": True}] * 9 + [{"confidence": 0.9, "correct": False}]
    res_good = measure_calibration(good, num_bins=5)
    assert res_good["ece"] == 0.0
    assert res_good["verdict"] == "well_calibrated"

    bad = [{"confidence": 0.95, "correct": False}] * 5
    res_bad = measure_calibration(bad, num_bins=5)
    assert res_bad["verdict"] == "miscalibrated"
    assert res_bad["brier_score"] > 0.8


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        weighted_majority_vote([])
    res = handle_tool_call("weighted_majority_vote", {"votes": [{"answer": "X"}]})
    assert res["winner"] == "X"


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"samples": ["yes ok", "ok yes", "no"]})
    assert main(["--tool", "self_consistency_cluster", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["consensus_ratio"] > 0.6
