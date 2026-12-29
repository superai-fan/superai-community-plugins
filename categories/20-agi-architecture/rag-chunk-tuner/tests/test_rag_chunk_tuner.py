"""Unit tests for rag-chunk-tuner plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_chunks,
    measure_recall,
    chunk_document,
    compare_strategies,
    handle_tool_call,
)
from src.rag_chunk_tuner import main


def _sample_doc() -> str:
    return (
        "# Architecture Overview\n"
        "The gateway enforces strict zero-trust capability checks before dispatching tools. "
        "Each plugin runs purely on standard library modules with deterministic outputs.\n\n"
        "# Memory Engine\n"
        "Cognitive retention follows an exponential forgetting curve paired with SM-2 intervals. "
        "Episodic records are clustered into semantic summaries when similarity exceeds threshold.\n\n"
        "# 评测与质量门禁\n"
        "离线基准测试同时支持量表打分与无偏 pass@k 估计。回归报告自动计算 McNemar 统计量。\n"
    )


def _sample_queries() -> list[dict]:
    return [
        {"query": "zero-trust capability checks", "expected_substring": "zero-trust"},
        {"query": "exponential forgetting curve", "expected_terms": ["forgetting", "curve", "SM-2"]},
        {"query": "无偏 pass@k 回归报告", "expected_substring": "McNemar"},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rag-chunk-tuner"
    assert {t["name"] for t in TOOL_SPEC} == {
        "chunk_document",
        "analyze_chunks",
        "measure_recall",
        "compare_strategies",
    }


def test_chunk_fixed_and_sliding_overlap():
    doc = _sample_doc()
    fixed = chunk_document(doc, strategy="fixed", max_tokens=30, overlap_tokens=0)
    sliding = chunk_document(doc, strategy="sliding", max_tokens=30, overlap_tokens=10)
    assert fixed["chunk_count"] >= 3
    assert sliding["chunk_count"] >= fixed["chunk_count"]
    assert sliding["overlap_ratio"] >= fixed["overlap_ratio"]


def test_chunk_sentence_and_heading_preserve_boundaries():
    doc = _sample_doc()
    sent = chunk_document(doc, strategy="sentence", max_tokens=45, overlap_tokens=10)
    head = chunk_document(doc, strategy="heading", max_tokens=80, overlap_tokens=0)
    assert sent["chunk_count"] >= 2
    assert head["chunk_count"] == 3
    assert all(c["heading"].startswith("#") for c in head["chunks"])


def test_analyze_chunks_metrics():
    doc = _sample_doc()
    head = chunk_document(doc, strategy="heading", max_tokens=80, overlap_tokens=0)
    health = analyze_chunks(head["chunks"], target_tokens=80)
    assert health["chunk_count"] == 3
    assert health["boundary_integrity"] == 1.0
    assert health["heading_coverage"] == 1.0
    assert health["duplicate_ratio"] == 0.0
    assert "cv" in health["token_stats"]


def test_analyze_chunks_detects_duplicates():
    dup = [{"text": "Same sentence.", "tokens": 3}, {"text": "Same sentence.", "tokens": 3}]
    health = analyze_chunks(dup, target_tokens=10)
    assert health["duplicate_ratio"] == 0.5


def test_measure_recall_mrr_and_recall():
    doc = _sample_doc()
    head = chunk_document(doc, strategy="heading", max_tokens=80, overlap_tokens=0)
    res = measure_recall(head["chunks"], _sample_queries(), k_values=[1, 3])
    assert res["metrics"]["recall@1"] == 1.0
    assert res["metrics"]["recall@3"] == 1.0
    assert res["mrr"] == 1.0


def test_compare_strategies_ranks_grid():
    res = compare_strategies(_sample_doc(), _sample_queries(), k_values=[1, 3])
    assert res["recommended"] is not None
    scores = [r["composite_score"] for r in res["comparison"]]
    assert scores == sorted(scores, reverse=True)
    assert len(res["comparison"]) == 4


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty"):
        chunk_document("   ")
    with pytest.raises(ValueError, match="overlap_tokens"):
        chunk_document("Hello world.", max_tokens=10, overlap_tokens=10)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("no_such_tool", {})


def test_handle_tool_call_and_cli(capsys):
    res = handle_tool_call("chunk_document", {"text": _sample_doc(), "strategy": "heading", "max_tokens": 80, "overlap_tokens": 0})
    assert res["chunk_count"] == 3
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"text": _sample_doc(), "queries": _sample_queries(), "k_values": [1, 2]})
    assert main(["--tool", "compare_strategies", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert "recommended" in out
