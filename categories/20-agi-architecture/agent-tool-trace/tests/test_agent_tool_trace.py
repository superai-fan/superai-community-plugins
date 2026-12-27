"""Unit tests for agent-tool-trace."""

from __future__ import annotations

import pytest

from src.agent_tool_trace import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_retry_amplification,
    build_call_tree,
    find_hotspot_chains,
    handle_tool_call,
    profile_tool_spans,
)


SPANS = [
    {"id": "root", "tool": "planner", "latency_ms": 500, "status": "ok", "attempt": 1},
    {"id": "c1", "parent_id": "root", "tool": "search", "latency_ms": 120, "status": "error", "attempt": 1},
    {"id": "c2", "parent_id": "root", "tool": "search", "latency_ms": 140, "status": "ok", "attempt": 2},
    {"id": "c3", "parent_id": "c2", "tool": "rerank", "latency_ms": 90, "status": "ok", "attempt": 1},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-tool-trace"
    assert len(TOOL_SPEC) == 4


def test_profile_tool_spans_metrics() -> None:
    res = profile_tool_spans(SPANS)
    assert res["span_count"] == 4
    assert res["overall_error_rate"] == 0.25
    by_tool = {r["tool"]: r for r in res["by_tool"]}
    assert by_tool["search"]["error_rate"] == 0.5
    assert by_tool["search"]["retries"] == 1


def test_build_call_tree_depth_and_self_time() -> None:
    res = build_call_tree(SPANS)
    assert res["root_count"] == 1
    assert res["max_depth"] == 3
    root = res["roots"][0]
    assert root["self_ms"] == 240.0


def test_analyze_retry_amplification() -> None:
    res = analyze_retry_amplification(SPANS)
    assert res["logical_calls"] == 3
    assert res["total_calls"] == 4
    assert res["overall_amplification"] > 1.3
    assert res["retry_latency_ms"] == 140.0


def test_find_hotspot_chains() -> None:
    res = find_hotspot_chains(SPANS, top_k=2)
    assert res["chain_count"] == 2
    assert res["failing_chain_count"] == 1
    assert "search(c1)" in res["failing_chains"][0]["path"]


def test_duplicate_span_id_raises() -> None:
    with pytest.raises(ValueError, match="duplicate span id"):
        profile_tool_spans([{"id": "dup", "tool": "a"}, {"id": "dup", "tool": "b"}])


def test_empty_spans_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        profile_tool_spans([])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("profile_tool_spans", {"spans": SPANS})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["tool_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
