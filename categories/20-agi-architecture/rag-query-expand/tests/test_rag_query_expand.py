"""Unit tests for rag-query-expand."""

from __future__ import annotations

import pytest

from src.rag_query_expand import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_hyde_spec,
    compile_retrieval_plan,
    decompose_query,
    expand_synonyms,
    handle_tool_call,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-query-expand"
    assert len(TOOL_SPEC) == 4


def test_decompose_query_comparison() -> None:
    res = decompose_query("Compare prefix caching vs sliding window memory")
    assert res["intent"] == "comparison"
    assert res["is_multi_hop"] is True
    assert res["subquery_count"] == 3


def test_decompose_query_multihop_zh() -> None:
    res = decompose_query("如何降低模型延迟以及优化推理成本？")
    assert res["is_multi_hop"] is True
    assert len(res["subqueries"]) == 2


def test_expand_synonyms_builtin_and_custom() -> None:
    res = expand_synonyms("Reduce RAG latency", lexicon={"rag": ["hybrid search"]}, max_variants=4)
    assert "latency" in res["matched_terms"]
    assert "hybrid search" in res["expanded_terms"]
    assert len(res["variants"]) >= 2


def test_build_hyde_spec_structure() -> None:
    res = build_hyde_spec("Why do cache misses spike after prompt edits?", domain="infra", target_words=80)
    assert res["intent"] == "causal"
    assert res["embedding_weight"] + res["original_query_weight"] == pytest.approx(1.0)
    assert "infra" in res["hyde_prompt"]


def test_compile_retrieval_plan() -> None:
    res = compile_retrieval_plan("Reduce latency and lower cost with cache", top_k_per_query=5)
    assert res["strategy"] == "multi_hop_rrf"
    assert res["fusion_method"] == "reciprocal_rank_fusion"
    assert res["total_retrieval_calls"] >= 2


def test_empty_query_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        decompose_query("   ")


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("expand_synonyms", {"query": "lower cost"})
    assert res["plugin_id"] == PLUGIN_ID
    assert "variants" in res
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
