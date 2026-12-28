"""Unit tests for git-commit-graph."""

from __future__ import annotations

import json
import pytest

from src.git_commit_graph import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_dag_topology,
    compare_ref_divergence,
    find_merge_base,
    handle_tool_call,
    main,
    render_dag_mermaid,
)


DAG = [
    {"sha": "c1", "parents": [], "message": "init"},
    {"sha": "c2", "parents": ["c1"], "message": "main work"},
    {"sha": "c3", "parents": ["c1"], "message": "feat A"},
    {"sha": "c4", "parents": ["c3"], "message": "feat B"},
    {"sha": "c5", "parents": ["c2", "c4"], "message": "merge feat"},
]


def test_find_merge_base_returns_lca():
    res = find_merge_base(DAG, "c2", "c4")
    assert res["merge_bases"] == ["c1"]
    assert res["is_criss_cross"] is False


def test_find_merge_base_detects_criss_cross():
    crisscross = [
        {"sha": "r", "parents": []},
        {"sha": "a1", "parents": ["r"]},
        {"sha": "b1", "parents": ["r"]},
        {"sha": "a2", "parents": ["a1", "b1"]},
        {"sha": "b2", "parents": ["b1", "a1"]},
    ]
    res = find_merge_base(crisscross, "a2", "b2")
    assert res["is_criss_cross"] is True
    assert res["merge_bases"] == ["a1", "b1"]


def test_compare_ref_divergence_diverged_and_fast_forward():
    div = compare_ref_divergence(DAG, "c2", "c4")
    assert div["relation"] == "diverged"
    assert div["ahead_count"] == 2
    assert div["behind_count"] == 1
    ff = compare_ref_divergence(DAG, "c1", "c4")
    assert ff["fast_forward"] is True
    assert ff["relation"] == "fast_forward"


def test_analyze_dag_topology_counts_nodes_and_depth():
    topo = analyze_dag_topology(DAG)
    assert topo["commit_count"] == 5
    assert topo["root_count"] == 1
    assert topo["head_count"] == 1
    assert topo["merge_count"] == 1
    assert topo["max_depth"] == 3
    assert topo["has_cycle"] is False


def test_analyze_dag_topology_detects_cycle():
    cyclic = [
        {"sha": "x1", "parents": ["x2"]},
        {"sha": "x2", "parents": ["x1"]},
    ]
    assert analyze_dag_topology(cyclic)["has_cycle"] is True


def test_render_dag_mermaid_includes_refs_and_edges():
    res = render_dag_mermaid(DAG, refs={"main": "c5", "feat": "c4"})
    mm = res["mermaid"]
    assert "flowchart LR" in mm
    assert "(main)" in mm
    assert "c_c1 --> c_c2" in mm


def test_validation_errors():
    with pytest.raises(ValueError, match="Unknown commit ref"):
        find_merge_base(DAG, "c1", "missing")
    with pytest.raises(ValueError, match="non-empty 'sha'"):
        analyze_dag_topology([{"parents": []}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("analyze_dag_topology", {"commits": DAG})
    assert res["commit_count"] == 5
    assert PLUGIN_ID == "superai-git-commit-graph"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "find_merge_base",
        "compare_ref_divergence",
        "analyze_dag_topology",
        "render_dag_mermaid",
    }
