"""Unit tests for agent-tool-rank."""

from __future__ import annotations

import pytest

from src.agent_tool_rank import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_catalog_ambiguity,
    batch_route_queries,
    estimate_schema_savings,
    handle_tool_call,
    select_tool_shortlist,
)


CATALOG = [
    {"name": "csv_pivot", "description": "Pivot and aggregate CSV tabular datasets", "tags": ["csv", "table", "表格"]},
    {"name": "wav_trim", "description": "Trim silence segments from WAV audio recordings", "tags": ["audio", "wav", "音频"]},
    {"name": "git_diff_stat", "description": "Summarize git diff commit line changes", "tags": ["git", "diff"]},
    {"name": "csv_export", "description": "Export tabular CSV datasets and aggregate rows", "tags": ["csv", "table"]},
    {"name": "schema_check", "description": "Validate JSON schema types and required fields", "tags": ["json", "schema"]},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-tool-rank"
    assert len(TOOL_SPEC) == 4


def test_select_tool_shortlist_bm25_and_cjk() -> None:
    res = select_tool_shortlist("如何处理表格 csv pivot", CATALOG, top_k=2)
    assert res["shortlist_size"] == 2
    assert res["selected_names"][0] == "csv_pivot"
    assert res["token_savings_pct"] > 40.0


def test_select_tool_shortlist_pinned_and_budget() -> None:
    res = select_tool_shortlist("wav audio", CATALOG, top_k=1, token_budget=500, pinned_tools=["schema_check"])
    assert "schema_check" in res["selected_names"]
    assert "wav_trim" in res["selected_names"]


def test_estimate_schema_savings() -> None:
    res = estimate_schema_savings("git diff", CATALOG, top_k=1, daily_calls=10000, input_price_per_million=3.0)
    assert res["saved_tokens_per_call"] > 0
    assert res["monthly_savings_usd"] > 0


def test_batch_route_queries_metrics() -> None:
    cases = [
        {"query": "trim silent wav audio", "expected_tools": ["wav_trim"]},
        {"query": "validate json schema required fields", "expected_tools": ["schema_check"]},
    ]
    res = batch_route_queries(cases, CATALOG, top_k=2)
    assert res["mean_recall_at_k"] == 1.0
    assert res["mrr"] == 1.0


def test_audit_catalog_ambiguity_finds_csv_overlap() -> None:
    res = audit_catalog_ambiguity(CATALOG, similarity_threshold=0.35)
    assert res["collision_count"] >= 1
    top = res["collisions"][0]
    assert {top["tool_a"], top["tool_b"]} == {"csv_export", "csv_pivot"}


def test_empty_tools_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        select_tool_shortlist("hello", [])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("select_tool_shortlist", {"query": "git diff", "tools": CATALOG, "top_k": 1})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["selected_names"] == ["git_diff_stat"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
