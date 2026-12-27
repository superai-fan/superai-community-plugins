"""Unit tests for superai-breadcrumb-nav-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_nav_tree,
    compute_nav_metrics,
    handle_tool_call,
    render_breadcrumb_html,
    resolve_breadcrumb_trail,
)
from src.breadcrumb_nav_qa import main


def _sample_routes() -> list[dict]:
    return [
        {"id": "home", "label": "Home", "path": "/"},
        {"id": "docs", "label": "Docs", "path": "/docs", "parent_id": "home"},
        {"id": "guides", "label": "Guides", "path": "/docs/guides", "parent_id": "docs"},
        {"id": "api", "label": "API", "path": "/docs/api", "parent_id": "docs"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-breadcrumb-nav-qa"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_nav_tree",
        "resolve_breadcrumb_trail",
        "render_breadcrumb_html",
        "compute_nav_metrics",
    ]


def test_audit_nav_tree_valid() -> None:
    res = audit_nav_tree(_sample_routes(), max_depth=3)
    assert res["valid"] is True
    assert res["score"] == 100
    assert res["orphan_routes"] == []


def test_audit_nav_tree_catches_duplicates_orphans_cycles_and_depth() -> None:
    routes = [
        {"id": "a", "label": "A", "path": "/a", "parent_id": "b"},
        {"id": "b", "label": "B", "path": "/b", "parent_id": "a"},
        {"id": "c", "label": "C", "path": "/C/bad", "parent_id": "ghost"},
        {"id": "d", "label": "D", "path": "/b"},
    ]
    res = audit_nav_tree(routes, max_depth=1)
    rules = {i["rule"] for i in res["issues"]}
    assert res["valid"] is False
    assert {"circular-parent", "orphan-route", "duplicate-path", "non-slug-path"} <= rules


def test_audit_nav_tree_depth_exceeded() -> None:
    routes = [
        {"id": "r0", "path": "/"},
        {"id": "r1", "path": "/a", "parent_id": "r0"},
        {"id": "r2", "path": "/a/b", "parent_id": "r1"},
        {"id": "r3", "path": "/a/b/c", "parent_id": "r2"},
    ]
    res = audit_nav_tree(routes, max_depth=2)
    assert res["deep_routes"] == ["r3"]


def test_resolve_breadcrumb_trail_by_id_and_path() -> None:
    by_id = resolve_breadcrumb_trail(_sample_routes(), "api")
    assert [i["id"] for i in by_id["trail"]] == ["home", "docs", "api"]
    assert by_id["trail"][-1]["is_current"] is True

    by_path = resolve_breadcrumb_trail(_sample_routes(), "/docs/guides/")
    assert by_path["target_id"] == "guides"
    with pytest.raises(ValueError, match="not found"):
        resolve_breadcrumb_trail(_sample_routes(), "unknown")


def test_render_breadcrumb_html_escaped_and_zero_cdn() -> None:
    routes = [
        {"id": "home", "label": "Home", "path": "/"},
        {"id": "x", "label": "<b>Leaf</b>", "path": "/leaf", "parent_id": "home"},
    ]
    res = render_breadcrumb_html(routes, "x", standalone=True)
    markup = res["html"]
    assert 'aria-label="Breadcrumb"' in markup
    assert 'aria-current="page"' in markup
    assert "&lt;b&gt;Leaf&lt;/b&gt;" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_compute_nav_metrics() -> None:
    m = compute_nav_metrics(_sample_routes())
    assert m["route_count"] == 4
    assert m["max_depth"] == 2
    assert m["leaf_count"] == 2
    assert m["max_branching_factor"] == 2
    assert m["depth_histogram"] == {"0": 1, "1": 1, "2": 2}


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_nav_metrics", {"routes": _sample_routes()})
    assert res["route_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
