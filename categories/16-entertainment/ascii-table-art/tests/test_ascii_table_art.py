"""Unit tests for ascii-table-art plugin."""

from __future__ import annotations

import pytest

from src.ascii_table_art import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_art_html,
    handle_tool_call,
    render_flowchart,
    render_tree_diagram,
    render_unicode_table,
)


def test_render_unicode_table_with_cjk_alignment() -> None:
    res = render_unicode_table(
        headers=["Name", "Score", "Rank"],
        rows=[["Alice", 95, 2], ["小林", 98, 1]],
        aligns=["left", "right", "center"],
        style="double",
    )
    assert res["row_count"] == 2
    assert "╔" in res["table"] and "╬" in res["table"]
    assert "小林" in res["table"]


def test_render_table_all_styles() -> None:
    for st in ("single", "double", "rounded", "ascii"):
        out = render_unicode_table(["A", "B"], [["1", "2"]], style=st)
        assert out["style"] == st


def test_render_vertical_and_horizontal_flowcharts() -> None:
    vert = render_flowchart([{"label": "Plan", "edge_label": "ok"}, {"label": "Build"}, {"label": "Ship"}], orientation="vertical")
    assert "▼" in vert["flowchart"]
    assert "ok" in vert["flowchart"]

    horiz = render_flowchart([{"label": "In"}, {"label": "Run"}, {"label": "Out"}], orientation="horizontal", style="ascii")
    assert "-->" in horiz["flowchart"]


def test_render_tree_diagram_unicode_and_ascii() -> None:
    tree = {
        "label": "project",
        "children": [
            {"label": "src", "children": [{"label": "app.py"}]},
            {"label": "tests"},
        ],
    }
    uni = render_tree_diagram(tree, ascii_only=False)
    assert uni["node_count"] == 4
    assert "├── src" in uni["tree"]
    assert "└── tests" in uni["tree"]

    asc = render_tree_diagram(tree, ascii_only=True)
    assert "+-- src" in asc["tree"]
    assert "`-- tests" in asc["tree"]


def test_export_art_html_zero_cdn_and_escaped() -> None:
    out = export_art_html("A < B & C", title="Art <Sheet>", dark=False)
    assert out["zero_cdn"] is True
    assert "Art &lt;Sheet&gt;" in out["html"]
    assert "A &lt; B &amp; C" in out["html"]
    assert "cdn." not in out["html"]


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-ascii-table-art"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("render_unicode_table", {"headers": ["K"], "rows": [["V"]]})
    assert out["columns"] == 1


def test_table_validation_errors() -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        render_unicode_table([], [])
    with pytest.raises(ValueError, match="Invalid alignment"):
        render_unicode_table(["A"], [["1"]], aligns=["justify"])
    with pytest.raises(ValueError, match="Unsupported style"):
        render_unicode_table(["A"], [["1"]], style="neon")


def test_flowchart_and_tree_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        render_flowchart([])
    with pytest.raises(ValueError, match="non-empty 'label'"):
        render_tree_diagram({})
