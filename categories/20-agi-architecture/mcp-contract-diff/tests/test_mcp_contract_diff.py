"""Unit tests for mcp-contract-diff."""

from __future__ import annotations

import pytest

from src.mcp_contract_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_tool_compatibility,
    detect_possible_renames,
    diff_tool_catalogs,
    handle_tool_call,
    render_contract_report_md,
)


CAT_V1 = [
    {
        "name": "search_docs",
        "description": "Search indexed documents.",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "maximum": 50},
                "mode": {"type": "string", "enum": ["bm25", "vector"]},
            },
        },
    },
    {
        "name": "fetch_page",
        "description": "Fetch one page.",
        "inputSchema": {"type": "object", "properties": {"page_id": {"type": "string"}, "format": {"type": "string"}}},
    },
]

CAT_V2 = [
    {
        "name": "search_docs",
        "description": "Search indexed documents.",
        "inputSchema": {
            "type": "object",
            "required": ["query", "lang"],
            "properties": {
                "query": {"type": "string"},
                "lang": {"type": "string"},
                "limit": {"type": "integer", "maximum": 20},
                "mode": {"type": "string", "enum": ["bm25"]},
            },
        },
    },
    {
        "name": "get_page",
        "description": "Get one page.",
        "inputSchema": {"type": "object", "properties": {"page_id": {"type": "string"}, "format": {"type": "string"}}},
    },
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mcp-contract-diff"
    assert len(TOOL_SPEC) == 4


def test_diff_tool_catalogs_breaking() -> None:
    res = diff_tool_catalogs(CAT_V1, CAT_V2)
    assert res["semver_bump"] == "major"
    assert res["backward_compatible"] is False
    assert res["removed_tools"] == ["fetch_page"]
    assert res["added_tools"] == ["get_page"]


def test_check_tool_compatibility_additive() -> None:
    t1 = {"name": "ping", "inputSchema": {"type": "object", "properties": {"a": {"type": "string"}}}}
    t2 = {"name": "ping", "inputSchema": {"type": "object", "properties": {"a": {"type": "string"}, "b": {"type": "boolean"}}}}
    res = check_tool_compatibility(t1, t2)
    assert res["compatible"] is True
    assert res["semver_bump"] == "minor"


def test_check_tool_compatibility_detects_bound_and_enum() -> None:
    res = check_tool_compatibility(CAT_V1[0], CAT_V2[0])
    kinds = {b["kind"] for b in res["breaking_changes"]}
    assert {"new_required_param", "bound_tightened", "enum_removed"} <= kinds


def test_detect_possible_renames() -> None:
    res = detect_possible_renames(CAT_V1, CAT_V2, min_similarity=0.8)
    assert res["candidate_count"] == 1
    assert res["candidates"][0]["old_name"] == "fetch_page"
    assert res["candidates"][0]["new_name"] == "get_page"


def test_render_contract_report_md() -> None:
    res = render_contract_report_md(CAT_V1, CAT_V2, "1.0", "2.0")
    assert "MAJOR" in res["markdown"]
    assert "fetch_page" in res["markdown"]


def test_missing_tool_name_raises() -> None:
    with pytest.raises(ValueError, match="missing non-empty"):
        diff_tool_catalogs([{"description": "no name"}], [])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("diff_tool_catalogs", {"catalog_v1": CAT_V1, "catalog_v2": CAT_V1})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["semver_bump"] == "patch"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
