"""Unit tests for rag-filter-plan."""

from __future__ import annotations

import pytest

from src.rag_filter_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_filter_in_memory,
    estimate_selectivity,
    handle_tool_call,
    plan_filter_execution,
    validate_filter_ast,
)


FLT_AND = {
    "op": "and",
    "children": [
        {"op": "eq", "field": "tenant", "value": "acme"},
        {"op": "gte", "field": "year", "value": 2025},
    ],
}

RECORDS = [
    {"id": "1", "metadata": {"tenant": "acme", "year": 2026}},
    {"id": "2", "metadata": {"tenant": "acme", "year": 2023}},
    {"id": "3", "metadata": {"tenant": "beta", "year": 2026}},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-filter-plan"
    assert len(TOOL_SPEC) == 4


def test_validate_filter_ast_valid_and_invalid() -> None:
    ok = validate_filter_ast(FLT_AND, allowed_fields=["tenant", "year"])
    assert ok["valid"] is True
    assert ok["fields_used"] == ["tenant", "year"]

    bad = validate_filter_ast({"op": "regex", "field": "secret", "value": ".*"}, allowed_fields=["tenant"])
    assert bad["valid"] is False
    assert bad["error_count"] >= 1


def test_estimate_selectivity_with_cardinality() -> None:
    res = estimate_selectivity(
        {"op": "eq", "field": "tenant", "value": "acme"},
        corpus_size=100000,
        field_stats={"tenant": {"cardinality": 500}},
    )
    assert res["selectivity"] == pytest.approx(0.002, abs=1e-4)
    assert res["estimated_matching_docs"] == 200


def test_plan_filter_execution_selects_strategies() -> None:
    narrow = plan_filter_execution(
        {"op": "eq", "field": "tenant", "value": "acme"},
        corpus_size=100000,
        field_stats={"tenant": {"cardinality": 500}},
    )
    assert narrow["strategy"] == "exact_metadata_prefilter_scan"

    broad = plan_filter_execution(
        {"op": "eq", "field": "lang", "value": "en"},
        corpus_size=100000,
        field_stats={"lang": {"cardinality": 2}},
    )
    assert broad["strategy"] == "post_filter_hnsw"

    mid = plan_filter_execution(
        {"op": "eq", "field": "team", "value": "core"},
        corpus_size=100000,
        field_stats={"team": {"cardinality": 5}},
    )
    assert mid["strategy"] == "hybrid_prefilter_hnsw"


def test_apply_filter_in_memory() -> None:
    res = apply_filter_in_memory(FLT_AND, RECORDS)
    assert res["matched_count"] == 1
    assert res["matched"][0]["id"] == "1"


def test_not_and_in_operators() -> None:
    flt = {"op": "not", "child": {"op": "in", "field": "tenant", "value": ["acme"]}}
    res = apply_filter_in_memory(flt, RECORDS)
    assert res["matched_count"] == 1
    assert res["matched"][0]["id"] == "3"


def test_invalid_filter_raises_on_estimate() -> None:
    with pytest.raises(ValueError, match="invalid filter"):
        estimate_selectivity({"op": "in", "field": "x", "value": "not-a-list"})


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("validate_filter_ast", {"filter": FLT_AND})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
