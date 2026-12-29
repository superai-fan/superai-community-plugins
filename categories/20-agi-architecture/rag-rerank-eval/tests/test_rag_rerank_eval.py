"""Unit tests for rag-rerank-eval plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_optimal_cutoff,
    handle_tool_call,
    measure_score_separation,
    sweep_thresholds,
    sweep_topk,
)
from src.rag_rerank_eval import main


def _logs() -> list[dict]:
    return [
        {
            "query": "q1",
            "hits": [
                {"id": "d1", "score": 0.92, "relevant": True, "tokens": 80},
                {"id": "d2", "score": 0.78, "relevant": True, "tokens": 90},
                {"id": "d3", "score": 0.30, "relevant": False, "tokens": 120},
                {"id": "d4", "score": 0.15, "relevant": False, "tokens": 100},
            ],
        },
        {
            "query": "q2",
            "hits": [
                {"id": "d5", "score": 0.88, "relevant": True, "tokens": 70},
                {"id": "d6", "score": 0.42, "relevant": False, "tokens": 110},
                {"id": "d7", "score": 0.22, "relevant": False, "tokens": 100},
            ],
        },
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rag-rerank-eval"
    assert {t["name"] for t in TOOL_SPEC} == {
        "sweep_thresholds",
        "sweep_topk",
        "find_optimal_cutoff",
        "measure_score_separation",
    }


def test_sweep_thresholds_finds_clean_separator():
    res = sweep_thresholds(_logs(), thresholds=[0.1, 0.5, 0.95])
    assert res["best_point"]["threshold"] == 0.5
    assert res["best_point"]["f1"] == 1.0
    assert res["best_point"]["waste_ratio"] == 0.0


def test_sweep_topk():
    res = sweep_topk(_logs(), k_values=[1, 2, 4])
    assert res["curve"][0]["precision"] == 1.0
    assert res["curve"][-1]["recall"] == 1.0


def test_find_optimal_cutoff_with_budget():
    opt = find_optimal_cutoff(_logs(), min_recall=0.9, max_tokens_per_query=200)
    assert opt["constraints_met"] is True
    assert opt["recommended"]["avg_tokens_per_query"] <= 200
    assert opt["recommended"]["f1"] == 1.0


def test_measure_score_separation():
    sep = measure_score_separation(_logs())
    assert sep["auc"] == 1.0
    assert sep["quality_band"] == "strong"
    assert sep["mean_gap"] > 0.5


def test_measure_score_separation_missing_class():
    res = measure_score_separation([{"hits": [{"score": 0.9, "relevant": True}]}])
    assert res["auc"] is None


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        sweep_thresholds([])
    res = handle_tool_call("measure_score_separation", {"logs": _logs()})
    assert res["auc"] == 1.0


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"logs": _logs()})
    assert main(["--tool", "find_optimal_cutoff", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["constraints_met"] is True
