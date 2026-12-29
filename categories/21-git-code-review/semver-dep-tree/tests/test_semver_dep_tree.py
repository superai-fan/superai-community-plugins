"""Unit tests for semver_dep_tree."""

from __future__ import annotations

import json
import pytest

from src.semver_dep_tree import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_diamond_conflicts,
    handle_tool_call,
    main,
    render_dep_tree_report,
    resolve_dep_tree,
    suggest_upgrade_paths,
)

DIAMOND_GRAPH = {
    "app": {"alpha": "1.0.0", "beta": "1.0.0"},
    "alpha": {"shared": "1.2.0"},
    "beta": {"shared": "2.4.0"},
    "shared": {},
}

CYCLIC_GRAPH = {
    "a": {"b": "1.0.0"},
    "b": {"a": "1.0.0"},
}


def test_resolve_dep_tree_depth_and_unique() -> None:
    res = resolve_dep_tree(DIAMOND_GRAPH, roots=["app"])
    assert res["unique_packages"] == 4
    assert res["max_depth"] == 2
    assert res["has_cycles"] is False


def test_resolve_dep_tree_detects_cycle() -> None:
    res = resolve_dep_tree(CYCLIC_GRAPH, roots=["a"])
    assert res["has_cycles"] is True
    assert res["cycle_count"] == 1


def test_detect_diamond_conflicts_major() -> None:
    res = detect_diamond_conflicts(DIAMOND_GRAPH, roots=["app"])
    assert res["has_conflicts"] is True
    assert res["major_conflict_count"] == 1
    assert res["conflicts"][0]["package"] == "shared"
    assert res["conflicts"][0]["major_versions"] == [1, 2]


def test_suggest_upgrade_paths() -> None:
    res = suggest_upgrade_paths(DIAMOND_GRAPH, roots=["app"])
    assert res["suggestion_count"] == 1
    sg = res["suggestions"][0]
    assert sg["recommended_version"] == "2.4.0"
    assert sg["upgrade_requirers"][0]["package"] == "alpha"


def test_render_dep_tree_report() -> None:
    rep = render_dep_tree_report(DIAMOND_GRAPH, roots=["app"])
    assert "ATTENTION" in rep["markdown"]
    assert "Recommended Upgrades" in rep["markdown"]
    assert "shared@2.4.0" in rep["markdown"]


def test_clean_tree_inferred_root() -> None:
    graph = {"root": {"lib": "1.0.0"}, "lib": {}}
    rep = render_dep_tree_report(graph)
    assert rep["tree"]["roots"] == ["root"]
    assert "CLEAN" in rep["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        resolve_dep_tree({})
    with pytest.raises(ValueError):
        detect_diamond_conflicts(DIAMOND_GRAPH, roots=[])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-semver-dep-tree"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("detect_diamond_conflicts", {"graph": DIAMOND_GRAPH, "roots": ["app"]})
    assert out["major_conflict_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
