"""Unit tests for rag-dedup-chunks."""

from __future__ import annotations

import pytest

from src.rag_dedup_chunks import (
    PLUGIN_ID,
    TOOL_SPEC,
    deduplicate_chunks,
    estimate_minhash_similarity,
    find_duplicate_pairs,
    handle_tool_call,
    summarize_corpus_redundancy,
)


CHUNKS = [
    {"id": "c1", "source": "docA", "text": "Prefix caching cuts latency and reduces prompt token costs significantly."},
    {"id": "c2", "source": "docB", "text": "Prefix caching cuts latency and reduces prompt token costs significantly!"},
    {"id": "c3", "source": "docC", "text": "Audio biquad filters adjust peaking and shelf frequencies in WAV streams."},
    {"id": "c4", "source": "docD", "text": "Prefix caching cuts latency and reduces prompt token costs in production."},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-dedup-chunks"
    assert len(TOOL_SPEC) == 4


def test_find_duplicate_pairs_exact_and_near() -> None:
    res = find_duplicate_pairs(CHUNKS, threshold=0.60, shingle_size=2)
    assert res["duplicate_pair_count"] >= 2
    kinds = {p["kind"] for p in res["pairs"]}
    assert "exact" in kinds
    assert "near_duplicate" in kinds


def test_deduplicate_chunks_preserves_provenance() -> None:
    res = deduplicate_chunks(CHUNKS, threshold=0.60, shingle_size=2, prefer="longest")
    assert res["original_count"] == 4
    assert res["unique_count"] == 2
    assert res["removed_count"] == 2
    big_cluster = max(res["kept_chunks"], key=lambda c: c["cluster_size"])
    assert set(big_cluster["provenance_sources"]) == {"docA", "docB", "docD"}


def test_estimate_minhash_similarity_close_to_exact() -> None:
    t1 = "alpha beta gamma delta epsilon zeta"
    t2 = "alpha beta gamma delta epsilon eta"
    res = estimate_minhash_similarity(t1, t2, shingle_size=2, num_hashes=128)
    assert res["abs_error"] < 0.25
    assert 0.0 < res["exact_jaccard"] < 1.0


def test_summarize_corpus_redundancy() -> None:
    res = summarize_corpus_redundancy(CHUNKS, threshold=0.60)
    assert res["duplicate_clusters"] == 1
    assert res["largest_cluster"] == 3
    assert res["chars_saved_pct"] > 30.0


def test_cjk_duplicate_detection() -> None:
    cjk = [
        {"id": "z1", "text": "前缀缓存可以显著降低智能体推理延迟与成本。"},
        {"id": "z2", "text": "前缀缓存可以显著降低智能体推理延迟与成本！"},
    ]
    res = deduplicate_chunks(cjk, threshold=0.7)
    assert res["unique_count"] == 1


def test_empty_chunks_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        find_duplicate_pairs([])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("summarize_corpus_redundancy", {"chunks": CHUNKS, "threshold": 0.6})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["unique_chunks"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
