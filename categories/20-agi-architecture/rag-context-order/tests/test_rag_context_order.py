"""Unit tests for rag-context-order."""

from __future__ import annotations

import pytest

from src.rag_context_order import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_context_layouts,
    handle_tool_call,
    reorder_grouped_by_doc,
    reorder_u_shaped,
    score_position_exposure,
)


CHUNKS = [
    {"id": "c1", "doc_id": "dA", "score": 0.98, "text": "top 1"},
    {"id": "c2", "doc_id": "dB", "score": 0.92, "text": "top 2"},
    {"id": "c3", "doc_id": "dC", "score": 0.60, "text": "mid 3"},
    {"id": "c4", "doc_id": "dD", "score": 0.25, "text": "low 4"},
    {"id": "c5", "doc_id": "dA", "score": 0.20, "text": "low 5"},
    {"id": "c6", "doc_id": "dE", "score": 0.15, "text": "low 6"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-context-order"
    assert len(TOOL_SPEC) == 4


def test_reorder_u_shaped_places_best_at_edges() -> None:
    res = reorder_u_shaped(CHUNKS, bias_end=False)
    ids = res["ordered_ids"]
    assert ids[0] == "c1"
    assert ids[-1] == "c2"
    assert res["exposure_after"] >= res["exposure_before"]


def test_reorder_u_shaped_bias_end() -> None:
    res = reorder_u_shaped(CHUNKS, bias_end=True)
    assert res["ordered_ids"][-1] == "c1"
    assert res["ordered_ids"][0] == "c2"


def test_reorder_grouped_by_doc_keeps_same_doc_contiguous() -> None:
    res = reorder_grouped_by_doc(CHUNKS)
    da_pos = [c["new_position"] for c in res["reordered_chunks"] if c["doc_id"] == "dA"]
    assert len(da_pos) == 2 and abs(da_pos[1] - da_pos[0]) == 1


def test_score_position_exposure_edge_beats_middle() -> None:
    good = [{"id": "a", "score": 1.0}, {"id": "b", "score": 0.0}, {"id": "c", "score": 1.0}]
    bad = [{"id": "b", "score": 0.0}, {"id": "a", "score": 1.0}, {"id": "c", "score": 0.0}]
    assert score_position_exposure(good)["exposure_score"] > score_position_exposure(bad)["exposure_score"]


def test_compare_context_layouts_recommends_u_shaped() -> None:
    res = compare_context_layouts(CHUNKS, middle_penalty=0.5)
    assert res["recommended_layout"].startswith("u_shaped")
    assert len(res["comparison"]) == 4


def test_empty_chunks_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        reorder_u_shaped([])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("reorder_u_shaped", {"chunks": CHUNKS})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["chunk_count"] == 6
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
