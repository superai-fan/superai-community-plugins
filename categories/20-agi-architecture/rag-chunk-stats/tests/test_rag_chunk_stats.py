"""Unit tests for rag-chunk-stats."""

from __future__ import annotations

import pytest

from src.rag_chunk_stats import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_language_mix,
    find_noise_chunks,
    handle_tool_call,
    profile_chunk_lengths,
    profile_vocabulary,
)


CHUNKS = [
    {"id": "c1", "text": "Prefix caching improves latency and lowers token costs across agent loops."},
    {"id": "c2", "text": "检索增强生成结合向量索引与词法打分提升回答准确率。"},
    {"id": "c3", "text": "   "},
    {"id": "c4", "text": "-------------------- !!! *** ??? ---"},
    {"id": "c5", "text": "spam spam spam spam spam spam spam spam spam spam"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-chunk-stats"
    assert len(TOOL_SPEC) == 4


def test_profile_chunk_lengths_stats_and_histogram() -> None:
    res = profile_chunk_lengths(CHUNKS, num_bins=4, min_healthy_tokens=5, max_healthy_tokens=100)
    assert res["chunk_count"] == 5
    assert len(res["histogram"]) == 4
    assert res["token_stats"]["p50"] >= res["token_stats"]["min"]
    assert "c3" in res["undersized_ids"]


def test_profile_vocabulary_richness() -> None:
    res = profile_vocabulary(CHUNKS[:2], top_n=5)
    assert res["unique_vocab"] > 10
    assert 0.5 <= res["type_token_ratio"] <= 1.0
    assert len(res["top_terms"]) == 5


def test_detect_language_mix_bilingual() -> None:
    res = detect_language_mix(CHUNKS[:2])
    assert res["dominant_script"] == "bilingual"
    assert res["ratios"]["cjk"] > 0.2
    assert res["ratios"]["latin"] > 0.2


def test_find_noise_chunks_all_types() -> None:
    res = find_noise_chunks(CHUNKS)
    assert res["noise_count"] == 3
    reasons = {n["reason"] for n in res["noise_chunks"]}
    assert reasons == {"empty_chunk", "symbol_dominated", "repetitive_noise"}


def test_empty_corpus_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        profile_chunk_lengths([])


def test_bad_chunk_type_raises() -> None:
    with pytest.raises(ValueError, match="dict or string"):
        profile_vocabulary([123])  # type: ignore[list-item]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("detect_language_mix", {"chunks": CHUNKS[:1]})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["dominant_script"] == "latin"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
