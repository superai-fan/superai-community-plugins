"""Unit tests for rag-chunk-overlap."""

from __future__ import annotations

import pytest

from src.rag_chunk_overlap import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chunk_boundaries,
    find_orphan_chunks,
    handle_tool_call,
    measure_overlap_waste,
    score_corpus_chunking,
)


CLEAN_CHUNKS = [
    {"id": "c1", "doc_id": "d1", "text": "First complete sentence explains the goal clearly. Second sentence adds detail."},
    {"id": "c2", "doc_id": "d1", "text": "Third sentence covers metrics and baselines. Fourth sentence concludes the section."},
]

BROKEN_CHUNKS = [
    {"id": "b1", "doc_id": "d2", "text": "Here is a code block.\n```python\nprint('hi')\n| a | b |"},
    {"id": "b2", "doc_id": "d2", "text": "| 1 | 2 |\ncontinues mid sentence without cap"},
    {"id": "b3", "doc_id": "d2", "text": "Tiny end."},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-chunk-overlap"
    assert len(TOOL_SPEC) == 4


def test_audit_chunk_boundaries_clean() -> None:
    res = audit_chunk_boundaries(CLEAN_CHUNKS)
    assert res["clean_chunk_count"] == 2
    assert sum(res["issue_counts"].values()) == 0


def test_audit_chunk_boundaries_detects_issues() -> None:
    res = audit_chunk_boundaries(BROKEN_CHUNKS)
    assert res["issue_counts"]["unclosed_code_fence"] == 1
    assert res["issue_counts"]["split_table"] == 1
    assert res["issue_counts"]["mid_sentence_end"] >= 1


def test_measure_overlap_waste_exact() -> None:
    shared = "shared overlap context block here"
    chunks = [
        {"id": "o1", "doc_id": "d1", "text": f"Intro sentence one. {shared}"},
        {"id": "o2", "doc_id": "d1", "text": f"{shared} Trailing summary sentence."},
    ]
    res = measure_overlap_waste(chunks, min_overlap_chars=10, max_healthy_ratio=0.2)
    assert res["overlapping_pairs"] == 1
    assert res["excessive_overlap_pairs"] == 1
    assert res["total_overlap_tokens"] > 0


def test_find_orphan_chunks_merge_target() -> None:
    res = find_orphan_chunks(BROKEN_CHUNKS, min_tokens=15)
    assert res["orphan_count"] >= 1
    tiny = next(o for o in res["orphans"] if o["id"] == "b3")
    assert tiny["suggested_merge_with"] == "b2"


def test_score_corpus_chunking_ranks_clean_above_broken() -> None:
    s_clean = score_corpus_chunking(CLEAN_CHUNKS, min_tokens=10)
    s_broken = score_corpus_chunking(BROKEN_CHUNKS, min_tokens=15)
    assert s_clean["integrity_score"] > s_broken["integrity_score"]
    assert s_clean["quality_band"] == "healthy"
    assert len(s_broken["recommendations"]) >= 2


def test_empty_chunks_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_chunk_boundaries([])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("score_corpus_chunking", {"chunks": CLEAN_CHUNKS, "min_tokens": 10})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["quality_band"] == "healthy"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
