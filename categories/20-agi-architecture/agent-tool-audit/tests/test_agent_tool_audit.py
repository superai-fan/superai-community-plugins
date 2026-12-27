"""Unit tests for agent-tool-audit."""

from __future__ import annotations

import pytest

from src.agent_tool_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tool_catalog,
    audit_tool_spec,
    check_param_depth,
    handle_tool_call,
    suggest_description_fixes,
)


GOOD_TOOL = {
    "name": "search_indexed_docs",
    "description": "Search indexed documentation chunks using BM25 and return ranked snippets with scores.",
    "inputSchema": {
        "type": "object",
        "required": ["query"],
        "properties": {
            "query": {"type": "string", "description": "Natural language search query."},
            "top_k": {"type": "integer", "description": "Maximum number of chunks to return."},
        },
    },
}

BAD_TOOL = {
    "name": "do",
    "description": "Does stuff",
    "inputSchema": {
        "type": "object",
        "required": ["missing_key"],
        "properties": {
            "mode": {"type": "string"},
            "x": {},
        },
    },
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-tool-audit"
    assert len(TOOL_SPEC) == 4


def test_audit_tool_spec_good() -> None:
    res = audit_tool_spec(GOOD_TOOL)
    assert res["grade"] == "good"
    assert res["clarity_score"] == 100.0
    assert res["issue_count"] == 0


def test_audit_tool_spec_flags_bad_tool() -> None:
    res = audit_tool_spec(BAD_TOOL)
    assert res["grade"] == "poor"
    codes = {i["code"] for i in res["issues"]}
    assert {"generic_or_short_name", "description_too_short", "vague_phrase", "required_missing_in_properties", "param_missing_type"} <= codes


def test_audit_tool_catalog_detects_overlap_and_dups() -> None:
    dup_tool = dict(GOOD_TOOL)
    res = audit_tool_catalog([GOOD_TOOL, dup_tool], overlap_threshold=0.5)
    assert res["duplicate_names"] == ["search_indexed_docs"]
    assert res["overlap_count"] == 1


def test_check_param_depth_detects_deep_schema() -> None:
    deep = {"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "object", "properties": {"c": {"type": "string"}}}}}}}
    res = check_param_depth(deep, max_depth=2)
    assert res["too_deep"] is True
    assert res["nesting_depth"] == 3


def test_suggest_description_fixes() -> None:
    res = suggest_description_fixes(BAD_TOOL)
    assert res["suggestion_count"] >= 4
    assert all(s["suggestion"] for s in res["suggestions"])


def test_empty_catalog_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_tool_catalog([])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("audit_tool_spec", {"tool": GOOD_TOOL})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["grade"] == "good"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
