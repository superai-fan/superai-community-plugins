"""Unit tests for agent-cost-trace plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    breakdown_by_agent,
    find_critical_path,
    handle_tool_call,
    profile_spans,
    render_flame_summary,
)
from src.agent_cost_trace import main


def _spans() -> list[dict]:
    return [
        {"id": "root", "parent": None, "agent": "coordinator", "model": "tier-a", "duration_ms": 1000, "tokens_in": 200, "tokens_out": 100, "cost_usd": 0.01},
        {"id": "plan", "parent": "root", "agent": "planner", "model": "tier-a", "duration_ms": 300, "tokens_in": 400, "tokens_out": 200, "cost_usd": 0.02},
        {"id": "exec", "parent": "root", "agent": "worker", "model": "tier-b", "duration_ms": 600, "tokens_in": 1000, "tokens_out": 500, "cost_usd": 0.05},
        {"id": "check", "parent": "exec", "agent": "reviewer", "model": "tier-a", "duration_ms": 200, "tokens_in": 300, "tokens_out": 100, "cost_usd": 0.01},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-cost-trace"
    assert {t["name"] for t in TOOL_SPEC} == {
        "profile_spans",
        "find_critical_path",
        "breakdown_by_agent",
        "render_flame_summary",
    }


def test_profile_spans_rollups():
    prof = profile_spans(_spans())
    assert prof["total_cost_usd"] == 0.09
    assert prof["total_tokens"] == 2800
    root = next(s for s in prof["spans"] if s["id"] == "root")
    assert root["inclusive_cost_usd"] == 0.09
    assert root["exclusive_duration_ms"] == 100.0


def test_find_critical_path_and_hotspots():
    cp = find_critical_path(_spans(), top_n=2)
    assert cp["critical_path"] == ["root", "exec", "check"]
    assert cp["top_cost_hotspots"][0]["id"] == "exec"


def test_breakdown_by_agent_and_model():
    by_agent = breakdown_by_agent(_spans(), group_by="agent")
    assert by_agent["groups"][0]["group"] == "worker"
    by_model = breakdown_by_agent(_spans(), group_by="model")
    assert len(by_model["groups"]) == 2


def test_render_flame_summary():
    out = render_flame_summary(_spans())
    assert out["line_count"] == 4
    assert "- root [coordinator]" in out["tree_text"]
    assert "    - check [reviewer]" in out["tree_text"]


def test_detects_missing_parent_and_cycle():
    with pytest.raises(ValueError, match="missing parent"):
        profile_spans([{"id": "a", "parent": "ghost"}])
    with pytest.raises(ValueError, match="own parent"):
        profile_spans([{"id": "a", "parent": "a"}])


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="group_by"):
        breakdown_by_agent(_spans(), group_by="invalid")
    res = handle_tool_call("profile_spans", {"spans": _spans()})
    assert res["span_count"] == 4


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"spans": _spans()})
    assert main(["--tool", "find_critical_path", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["critical_path"][0] == "root"
