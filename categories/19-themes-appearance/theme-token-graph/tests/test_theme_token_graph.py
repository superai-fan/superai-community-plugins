"""Unit tests for theme-token-graph."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_token_graph,
    compute_blast_radius,
    export_graph_mermaid,
    find_dead_tokens,
    handle_tool_call,
    main,
)


TOKEN_TREE = {
    "base": {
        "indigo": {"$value": "#4f46e5"},
        "orphan": {"$value": "#94a3b8"},
    },
    "semantic": {
        "primary": {"$value": "{base.indigo}"},
        "link": {"$value": "{semantic.primary}"},
    },
    "component": {
        "btn-bg": {"$value": "{semantic.primary}"},
        "nav-link": {"$value": "{semantic.link}"},
    },
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-theme-token-graph"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_token_graph",
        "compute_blast_radius",
        "find_dead_tokens",
        "export_graph_mermaid",
    }


def test_analyze_token_graph_stats_and_hotspots() -> None:
    res = analyze_token_graph(TOKEN_TREE)
    assert res["node_count"] == 6
    assert res["edge_count"] == 4
    assert res["cycle_count"] == 0
    assert res["broken_refs"] == []
    assert res["longest_chain_length"] == 3
    assert res["hotspots"][0]["token"] == "semantic.primary"
    assert res["hotspots"][0]["direct_dependents"] == 2


def test_analyze_token_graph_cycles_and_broken_refs() -> None:
    bad = {
        "a": "{b}",
        "b": "{a}",
        "c": "{missing}",
    }
    res = analyze_token_graph(bad)
    assert res["cycle_count"] == 1
    assert len(res["broken_refs"]) == 1
    assert res["broken_refs"][0]["missing"] == "missing"


def test_compute_blast_radius_direct_and_transitive() -> None:
    blast = compute_blast_radius(TOKEN_TREE, "base.indigo")
    assert blast["direct_dependents"] == ["semantic.primary"]
    assert set(blast["transitive_dependents"]) == {"semantic.link", "component.btn-bg", "component.nav-link"}
    assert blast["impacted_count"] == 4
    assert blast["impact_ratio"] == 0.8


def test_find_dead_tokens_with_ignore_prefixes() -> None:
    all_dead = find_dead_tokens(TOKEN_TREE)
    assert "base.orphan" in all_dead["dead_tokens"]
    assert "component.btn-bg" in all_dead["dead_tokens"]
    filtered = find_dead_tokens(TOKEN_TREE, ignore_prefixes=["component."])
    assert filtered["dead_tokens"] == ["base.orphan"]


def test_export_graph_mermaid_with_focus_highlight() -> None:
    out = export_graph_mermaid(TOKEN_TREE, focus_token="base.indigo")
    mm = out["mermaid"]
    assert "flowchart LR" in mm
    assert "classDef impacted" in mm
    assert out["highlighted_count"] == 5


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("analyze_token_graph", {"tokens": TOKEN_TREE})
    assert res["node_count"] == 6
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "find_dead_tokens", "--args", json.dumps({"tokens": TOKEN_TREE})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dead_count"] == 3


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        analyze_token_graph({})
    with pytest.raises(ValueError):
        compute_blast_radius(TOKEN_TREE, "base.missing")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
