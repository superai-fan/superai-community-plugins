"""Unit tests for rag-bm25-tuner."""

from __future__ import annotations

import pytest

from src.rag_bm25_tuner import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_stopword_modes,
    grid_tune_bm25,
    handle_tool_call,
    inspect_corpus_stats,
    search_bm25,
)


DOCS = [
    {"id": "d1", "text": "The prefix cache reduces latency and token cost for agent prompts."},
    {"id": "d2", "text": "The audio equalizer applies biquad peaking filters to WAV recordings."},
    {"id": "d3", "text": "The schema validator checks JSON types and required properties strictly."},
    {"id": "d4", "text": "The prompt cache invalidates when early system instructions change."},
]

QUERIES = [
    {"query": "prefix cache latency", "relevant_ids": ["d1"]},
    {"query": "biquad audio filter", "relevant_ids": ["d2"]},
    {"query": "JSON schema validator", "relevant_ids": ["d3"]},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-bm25-tuner"
    assert len(TOOL_SPEC) == 4


def test_search_bm25_ranks_match_first() -> None:
    res = search_bm25("prefix cache latency", DOCS, top_k=2)
    assert res["hits"][0]["id"] == "d1"
    assert res["hits"][0]["score"] > res["hits"][1]["score"]


def test_grid_tune_bm25_returns_best() -> None:
    res = grid_tune_bm25(DOCS, QUERIES, k1_grid=[0.8, 1.5], b_grid=[0.25, 0.75], top_k=3)
    assert res["grid_size"] == 4
    assert res["best_params"]["mrr"] == 1.0
    assert res["best_params"]["recall_at_k"] == 1.0


def test_compare_stopword_modes() -> None:
    res = compare_stopword_modes(DOCS, QUERIES, top_k=3)
    assert res["recommended_mode"] in ("with_stopwords", "without_stopwords")
    assert "with_stopwords" in res and "without_stopwords" in res


def test_inspect_corpus_stats_finds_common_word() -> None:
    res = inspect_corpus_stats(DOCS, df_ratio_threshold=0.75)
    terms = {c["term"] for c in res["stopword_candidates"]}
    assert "the" in terms
    assert res["doc_count"] == 4


def test_empty_docs_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        search_bm25("test", [])


def test_empty_queries_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        grid_tune_bm25(DOCS, [])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("search_bm25", {"query": "audio filter", "docs": DOCS, "top_k": 1})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["hits"][0]["id"] == "d2"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
