"""Unit tests for svg-org-chart-gen plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_org_chart_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_org_tree,
    compute_tree_layout,
    handle_tool_call,
    main,
    render_org_chart_svg,
    render_org_markdown,
)

ORG_TREE = {
    "id": "eng",
    "name": "Engineering <HQ>",
    "role": "VP Engineering",
    "children": [
        {
            "id": "plat",
            "name": "Platform",
            "role": "Director",
            "children": [
                {"id": "api", "name": "Gateway API", "role": "Service Owner"},
                {"id": "db", "name": "Storage Core", "role": "Service Owner"},
            ],
        },
        {"id": "sec", "name": "Security", "role": "Lead"},
    ],
}


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-org-chart-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_tree_layout",
        "audit_org_tree",
        "render_org_chart_svg",
        "render_org_markdown",
    }


def test_compute_tree_layout_no_overlap() -> None:
    layout = compute_tree_layout(ORG_TREE)
    assert layout["node_count"] == 5
    assert layout["leaf_count"] == 3
    assert layout["max_depth"] == 2
    # Leaf centers strictly increasing
    leaves = sorted((n for n in layout["nodes"] if n["direct_children"] == 0), key=lambda x: x["cx"])
    assert leaves[0]["cx"] < leaves[1]["cx"] < leaves[2]["cx"]


def test_audit_org_tree_clean_and_issues() -> None:
    ok = audit_org_tree(ORG_TREE, max_span=3, max_depth=3)
    assert ok["valid"] is True
    assert ok["finding_count"] == 0

    bad = {
        "id": "r",
        "name": "Root",
        "children": [
            {"id": "dup", "name": "A"},
            {"id": "dup", "name": "B", "children": [{"id": "c", "name": "C", "children": [{"id": "d", "name": "D"}]}]},
        ],
    }
    res = audit_org_tree(bad, max_span=1, max_depth=2)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "DUPLICATE_ID" in codes
    assert "WIDE_SPAN" in codes
    assert "SINGLE_CHILD_LAYER" in codes
    assert "DEEP_HIERARCHY" in codes


def test_render_org_chart_svg_light_and_dark() -> None:
    light = render_org_chart_svg(ORG_TREE, title="Org <2026>", theme="light")
    root = ET.fromstring(light["svg"])
    assert root.tag.endswith("svg")
    assert "Engineering &lt;HQ&gt;" in light["svg"]
    assert "Org &lt;2026&gt;" in light["svg"]

    dark = render_org_chart_svg(ORG_TREE, theme="dark")
    ET.fromstring(dark["svg"])
    assert "#0b1120" in dark["svg"]


def test_render_org_markdown() -> None:
    out = render_org_markdown(ORG_TREE, title="Services")
    assert "# Services" in out["markdown"]
    assert "**Engineering <HQ>**" in out["markdown"]
    assert "Gateway API" in out["markdown"]


def test_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_org_chart_svg(ORG_TREE, theme="retro")


def test_invalid_root_raises() -> None:
    with pytest.raises(ValueError, match="non-empty 'name'"):
        compute_tree_layout({})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("compute_tree_layout", {"root": ORG_TREE})
    assert out["node_count"] == 5
