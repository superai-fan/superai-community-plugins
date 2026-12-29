"""Unit tests for rag-citation-map."""

from __future__ import annotations

import pytest

from src.rag_citation_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    align_answer_to_sources,
    check_citation_tags,
    find_ungrounded_sentences,
    handle_tool_call,
    render_alignment_markdown,
)


SOURCES = [
    {"id": "s1", "text": "Cloud revenue grew 24 percent in 2026 due to enterprise adoption."},
    {"id": "s2", "text": "Latency dropped to 45 ms after enabling prefix caching across clusters."},
]

ANSWER = (
    "Cloud revenue grew 24 percent in 2026 [s1]. "
    "Latency dropped to 45 ms with prefix caching [s2]. "
    "Mars colony shipments reached 900 units last Friday [s1]."
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-citation-map"
    assert len(TOOL_SPEC) == 4


def test_align_answer_to_sources_scores() -> None:
    res = align_answer_to_sources(ANSWER, SOURCES, support_threshold=0.30)
    assert res["sentence_count"] == 3
    assert res["alignments"][0]["best_source_id"] == "s1"
    assert res["alignments"][1]["best_source_id"] == "s2"
    assert res["alignments"][0]["grounded"] is True
    assert res["alignments"][2]["grounded"] is False


def test_find_ungrounded_sentences() -> None:
    res = find_ungrounded_sentences(ANSWER, SOURCES, support_threshold=0.30)
    assert res["ungrounded_count"] == 1
    assert "Mars colony" in res["ungrounded_sentences"][0]["sentence"]


def test_check_citation_tags_flags_mismatch_and_unknown() -> None:
    bad_ans = "Cloud revenue grew 24 percent [s2]. Extra claim [s99]."
    res = check_citation_tags(bad_ans, SOURCES, min_tag_support=0.25)
    assert res["citations_valid"] is False
    issues = {i["issue"] for i in res["issues"]}
    assert "weak_tag_support" in issues
    assert "unknown_source_id" in issues


def test_render_alignment_markdown_table() -> None:
    res = render_alignment_markdown(ANSWER, SOURCES, support_threshold=0.30)
    md = res["markdown"]
    assert "| s1 | s2 |" in md
    assert "grounded" in md
    assert "ungrounded" in md


def test_cjk_support_matching() -> None:
    srcs = [{"id": "c1", "text": "系统支持离线审计与零依赖部署。"}]
    res = align_answer_to_sources("该系统支持离线审计。", srcs, support_threshold=0.25)
    assert res["grounded_count"] == 1


def test_empty_answer_or_sources_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        align_answer_to_sources("", SOURCES)
    with pytest.raises(ValueError, match="non-empty"):
        align_answer_to_sources("Hello.", [])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("find_ungrounded_sentences", {"answer": ANSWER, "sources": SOURCES})
    assert res["plugin_id"] == PLUGIN_ID
    assert "ungrounded_count" in res
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
