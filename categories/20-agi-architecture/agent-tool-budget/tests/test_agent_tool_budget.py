"""Unit tests for agent-tool-budget."""

from __future__ import annotations

import pytest

from src.agent_tool_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tool_quotas,
    detect_runaway_calls,
    handle_tool_call,
    project_remaining_budget,
    recommend_quota_caps,
)


TRACE_OK = [
    {"step": 1, "tool": "search", "cost_usd": 0.02, "tokens": 200, "depth": 1, "args": {"q": "alpha"}},
    {"step": 2, "tool": "fetch", "cost_usd": 0.03, "tokens": 350, "depth": 2, "args": {"id": "d1"}},
    {"step": 3, "tool": "search", "cost_usd": 0.02, "tokens": 180, "depth": 1, "args": {"q": "beta"}},
]

TRACE_RUNAWAY = [
    {"step": 1, "tool": "search", "cost_usd": 0.02, "depth": 1, "args": {"q": "same"}},
    {"step": 2, "tool": "search", "cost_usd": 0.02, "depth": 1, "args": {"q": "same"}},
    {"step": 3, "tool": "search", "cost_usd": 0.02, "depth": 2, "args": {"q": "same"}},
    {"step": 4, "tool": "search", "cost_usd": 0.25, "depth": 4, "args": {"q": "huge"}},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-tool-budget"
    assert len(TOOL_SPEC) == 4


def test_audit_tool_quotas_pass() -> None:
    res = audit_tool_quotas(TRACE_OK, quotas={"search": {"max_calls": 3, "max_cost_usd": 0.1}}, global_cost_ceiling_usd=1.0)
    assert res["verdict"] == "pass"
    assert res["violation_count"] == 0
    assert res["total_calls"] == 3


def test_audit_tool_quotas_violations() -> None:
    res = audit_tool_quotas(
        TRACE_RUNAWAY,
        quotas={"search": {"max_calls": 2, "max_cost_usd": 0.1, "max_depth": 2}},
        global_cost_ceiling_usd=0.2,
    )
    assert res["verdict"] == "block"
    codes = {v["code"] for v in res["violations"]}
    assert {"global_cost_exceeded", "call_quota_exceeded", "cost_ceiling_exceeded", "depth_limit_exceeded"} <= codes


def test_detect_runaway_calls_all_patterns() -> None:
    res = detect_runaway_calls(TRACE_RUNAWAY, max_consecutive_same_tool=3, max_duplicate_args=2, spike_multiplier=3.0)
    assert res["runaway_detected"] is True
    codes = {f["code"] for f in res["findings"]}
    assert "consecutive_tool_burst" in codes
    assert "duplicate_args_loop" in codes
    assert "cost_spike" in codes


def test_project_remaining_budget_limits() -> None:
    res = project_remaining_budget(TRACE_OK, quotas={"search": {"max_calls": 4}}, global_cost_ceiling_usd=0.5)
    assert res["remaining_global_usd"] == pytest.approx(0.43, abs=1e-4)
    assert res["projections"]["search"]["remaining_calls_estimate"] == 2
    assert res["projections"]["search"]["limiting_factor"] == "quota_calls"


def test_recommend_quota_caps_from_history() -> None:
    res = recommend_quota_caps([TRACE_OK, TRACE_RUNAWAY], headroom_factor=1.5, min_call_cap=2)
    assert res["trace_count"] == 2
    assert res["recommended_quotas"]["search"]["max_calls"] >= 4
    assert res["recommended_quotas"]["fetch"]["max_calls"] >= 2


def test_missing_tool_name_raises() -> None:
    with pytest.raises(ValueError, match="missing non-empty"):
        audit_tool_quotas([{"step": 1, "cost_usd": 0.01}])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("detect_runaway_calls", {"trace": TRACE_RUNAWAY})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["runaway_detected"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
