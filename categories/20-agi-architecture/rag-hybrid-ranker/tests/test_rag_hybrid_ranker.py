"""Unit tests for rag-hybrid-ranker plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_fusion_methods,
    fuse_rankings,
    handle_tool_call,
    measure_ranking_metrics,
    mmr_rerank,
)
from src.rag_hybrid_ranker import main


def _lists() -> dict:
    return {
        "bm25": [{"id": "d1", "score": 14.0}, {"id": "d2", "score": 11.0}, {"id": "d3", "score": 4.0}],
        "dense": [{"id": "d2", "score": 0.92}, {"id": "d4", "score": 0.85}, {"id": "d1", "score": 0.70}],
    }


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rag-hybrid-ranker"
    assert {t["name"] for t in TOOL_SPEC} == {
        "fuse_rankings",
        "mmr_rerank",
        "measure_ranking_metrics",
        "compare_fusion_methods",
    }


def test_fuse_rankings_all_methods():
    for method in ("rrf", "minmax", "zscore"):
        res = fuse_rankings(_lists(), method=method, top_k=3)
        assert len(res["results"]) == 3
        assert res["results"][0]["id"] in {"d1", "d2"}


def test_fuse_rankings_respects_weights():
    res = fuse_rankings(_lists(), method="minmax", weights={"bm25": 0.0, "dense": 1.0}, top_k=2)
    assert res["results"][0]["id"] == "d2"
    assert res["results"][1]["id"] == "d4"


def test_mmr_rerank_promotes_diversity():
    cands = [
        {"id": "a1", "score": 0.95, "text": "zero trust sandbox policy scopes"},
        {"id": "a2", "score": 0.92, "text": "zero trust sandbox policy scope"},
        {"id": "b1", "score": 0.85, "text": "ebbinghaus memory decay curve sm2"},
    ]
    res = mmr_rerank(cands, top_k=2, lambda_param=0.5)
    ids = [r["id"] for r in res["results"]]
    assert ids == ["a1", "b1"]


def test_measure_ranking_metrics():
    m = measure_ranking_metrics(["d2", "d3", "d1"], {"d1": 2.0, "d2": 1.0}, k=3)
    assert m["mrr"] == 1.0
    assert m["recall@3"] == 1.0
    assert 0.5 < m["ndcg@3"] < 1.0


def test_compare_fusion_methods():
    queries = [{"lists": _lists(), "relevance": {"d2": 2.0, "d1": 1.0}}]
    res = compare_fusion_methods(queries, k=3)
    assert res["recommended"] in {"rrf", "minmax", "zscore"}
    assert len(res["comparison"]) == 3


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="unsupported fusion method"):
        fuse_rankings(_lists(), method="magic")
    res = handle_tool_call("fuse_rankings", {"lists": _lists()})
    assert res["retriever_count"] == 2


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"lists": _lists(), "method": "rrf"})
    assert main(["--tool", "fuse_rankings", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["method"] == "rrf"
