"""Unit tests for tool-route-bench plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_routers,
    detect_tool_overlap,
    handle_tool_call,
    route_query,
    score_router,
)
from src.tool_route_bench import main


def _tools() -> list[dict]:
    return [
        {"name": "render_mermaid", "tags": ["diagram", "flowchart"], "description": "Render workflow graphs as Mermaid flowchart diagrams."},
        {"name": "calc_budget", "tags": ["tokens", "cost"], "description": "Calculate monthly token spend and budget quotas."},
        {"name": "audit_policy", "tags": ["sandbox", "security"], "description": "Audit tool capability scopes and sandbox permissions."},
        {"name": "draw_flowchart", "tags": ["diagram", "flowchart"], "description": "Draw workflow diagrams and Mermaid flowchart charts."},
    ]


def _cases() -> list[dict]:
    return [
        {"query": "check monthly token cost budget", "expected_tool": "calc_budget"},
        {"query": "audit sandbox capability permissions", "expected_tool": "audit_policy"},
        {"query": "render mermaid workflow graph", "expected_tool": "render_mermaid"},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-tool-route-bench"
    assert {t["name"] for t in TOOL_SPEC} == {
        "route_query",
        "score_router",
        "compare_routers",
        "detect_tool_overlap",
    }


def test_route_query_all_algorithms():
    for algo in ("keyword", "tfidf", "bm25"):
        res = route_query("monthly token cost budget", _tools(), algorithm=algo, top_k=2)
        assert res["selected"] == "calc_budget"
        assert len(res["ranking"]) == 2


def test_score_router_accuracy_and_confusion():
    res = score_router(_tools(), _cases(), algorithm="bm25", k=2)
    assert res["top1_accuracy"] == 1.0
    assert res["top2_accuracy"] == 1.0
    assert res["mrr"] == 1.0
    assert res["confusion_matrix"]["calc_budget"]["calc_budget"] == 1


def test_compare_routers():
    cmp_res = compare_routers(_tools(), _cases(), k=2)
    assert cmp_res["recommended"] in {"keyword", "tfidf", "bm25"}
    assert len(cmp_res["comparison"]) == 3


def test_detect_tool_overlap_flags_similar_pair():
    res = detect_tool_overlap(_tools(), similarity_threshold=0.4)
    pairs = [{p["tool_a"], p["tool_b"]} for p in res["overlaps"]]
    assert {"render_mermaid", "draw_flowchart"} in pairs


def test_route_query_cjk():
    tools = [
        {"name": "bill_calc", "description": "计算每月令牌预算与费用报表"},
        {"name": "graph_draw", "description": "渲染多智能体流程图与拓扑结构"},
    ]
    res = route_query("计算每月令牌预算", tools, algorithm="bm25")
    assert res["selected"] == "bill_calc"


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="unsupported algorithm"):
        route_query("test", _tools(), algorithm="neural")
    res = handle_tool_call("detect_tool_overlap", {"tools": _tools()})
    assert res["tool_count"] == 4


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"query": "audit sandbox permissions", "tools": _tools()})
    assert main(["--tool", "route_query", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["selected"] == "audit_policy"
