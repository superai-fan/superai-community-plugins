"""Unit tests for story-char-graph plugin."""

from __future__ import annotations

import pytest

from src.story_char_graph import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_character_network,
    audit_pov_balance,
    export_relationship_mermaid,
    export_scene_matrix_md,
    handle_tool_call,
)


def _sample_scenes() -> list[dict]:
    return [
        {"id": "ch1", "pov": "Lin", "characters": ["Lin", "Kai"]},
        {"id": "ch2", "pov": "Mei", "characters": ["Lin", "Mei", "Kai"]},
        {"id": "ch3", "pov": "Lin", "characters": ["Lin", "Mei"]},
        {"id": "ch4", "pov": "Lin", "characters": ["Lin", "Solo"]},
    ]


def test_analyze_character_network_centrality_and_pairs() -> None:
    net = analyze_character_network(_sample_scenes(), cast=["Ghost"])
    assert net["character_count"] == 5
    assert net["rankings"][0]["character"] == "Lin"
    assert net["rankings"][0]["centrality"] == 0.75
    assert "Ghost" in net["unused_cast"]
    assert "Ghost" in net["isolated_characters"]
    assert net["top_pairs"][0]["shared_scenes"] == 2


def test_isolated_single_character_scene() -> None:
    net = analyze_character_network([{"id": "s1", "characters": ["Hermit"]}])
    assert net["isolated_characters"] == ["Hermit"]
    assert net["edge_count"] == 0


def test_audit_pov_balance_and_gaps() -> None:
    res = audit_pov_balance(_sample_scenes())
    assert res["scenes_with_pov"] == 4
    assert res["pov_breakdown"][0]["character"] == "Lin"
    assert res["pov_breakdown"][0]["share"] == 0.75
    assert res["pov_gini"] > 0.0
    assert res["max_absence_gaps"]["Solo"] == 3


def test_pov_balance_perfect_equality() -> None:
    res = audit_pov_balance([{"id": "a", "pov": "A"}, {"id": "b", "pov": "B"}])
    assert res["pov_gini"] == 0.0


def test_export_relationship_mermaid_with_factions() -> None:
    out = export_relationship_mermaid(_sample_scenes(), factions={"Lin": "Guild", "Kai": "Guild"}, min_weight=2)
    assert out["mermaid"].startswith("graph LR")
    assert 'subgraph Guild["Guild"]' in out["mermaid"]
    assert "---|2|" in out["mermaid"]


def test_export_scene_matrix_md() -> None:
    out = export_scene_matrix_md(_sample_scenes())
    assert out["character_count"] == 4
    assert "| Lin | ✓ | ✓ | ✓ | ✓ | 4 |" in out["markdown"]


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-story-char-graph"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("analyze_character_network", {"scenes": _sample_scenes()})
    assert out["scene_count"] == 4


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        analyze_character_network([])
    with pytest.raises(ValueError, match="cannot be empty"):
        audit_pov_balance([])
    with pytest.raises(ValueError, match="min_weight"):
        export_relationship_mermaid(_sample_scenes(), min_weight=0)
