"""Unit tests for svg-chart-legend."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_distinct_markers,
    audit_legend_accessibility,
    handle_tool_call,
    main,
    render_html_legend,
    render_svg_legend,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-chart-legend"
    assert {t["name"] for t in TOOL_SPEC} == {
        "render_svg_legend",
        "render_html_legend",
        "assign_distinct_markers",
        "audit_legend_accessibility",
    }


def test_assign_distinct_markers_pairs_colors_and_shapes() -> None:
    res = assign_distinct_markers(["Revenue", "Cost", "Profit", "Margin"])
    assert res["count"] == 4
    markers = [item["marker"] for item in res["items"]]
    assert markers == ["circle", "square", "triangle", "diamond"]
    assert len({item["color"] for item in res["items"]}) == 4


def test_render_svg_legend_all_layouts_valid_xml() -> None:
    items = assign_distinct_markers(["API", "DB", "Cache", "Queue"])["items"]
    items[0]["value"] = "42%"
    for layout in ("horizontal", "vertical", "wrapped"):
        out = render_svg_legend(items, layout=layout, columns=2, theme="dark", title="Latency")
        assert out["layout"] == layout
        assert "<title>Latency</title>" in out["svg"]
        assert "<script" not in out["svg"].lower()
        root = ET.fromstring(out["svg"])
        assert root.tag.endswith("svg")


def test_render_svg_legend_dash_and_line_markers() -> None:
    items = [
        {"label": "Target", "color": "#0072b2", "marker": "dash"},
        {"label": "Actual", "color": "#d55e00", "marker": "line"},
    ]
    out = render_svg_legend(items, layout="horizontal", theme="light")
    assert "stroke-dasharray=" in out["svg"]
    ET.fromstring(out["svg"])


def test_render_html_legend_zero_cdn_and_escaped() -> None:
    items = [{"label": "A & B <1>", "color": "#0072b2", "marker": "circle", "value": "10"}]
    res = render_html_legend(items, layout="vertical", theme="light")
    assert 'role="list"' in res["html"]
    assert "A &amp; B &lt;1&gt;" in res["html"]
    assert "cdn." not in res["html"]
    assert "<script" not in res["html"].lower()


def test_audit_legend_accessibility_contrast_and_duplicates() -> None:
    items = [
        {"label": "One", "color": "#0072b2", "marker": "circle"},
        {"label": "Two", "color": "#0072b2", "marker": "circle"},
        {"label": "Pale", "color": "#e2e8f0", "marker": "square"},
    ]
    audit = audit_legend_accessibility(items, bg_color="#ffffff")
    codes = {f["code"] for f in audit["findings"]}
    assert audit["passed"] is False
    assert "duplicate_encoding" in codes
    assert "low_swatch_contrast" in codes
    assert "shared_color" in codes


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("assign_distinct_markers", {"labels": ["X", "Y"]})
    assert res["count"] == 2
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "render_html_legend", "--args", json.dumps({"items": res["items"]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["item_count"] == 2


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        assign_distinct_markers([])
    with pytest.raises(ValueError):
        render_svg_legend([], layout="horizontal")
    with pytest.raises(ValueError):
        render_svg_legend([{"label": "A", "marker": "star"}])
    with pytest.raises(ValueError):
        render_svg_legend([{"label": "A", "color": "not-hex"}], layout="horizontal")
    with pytest.raises(ValueError):
        render_html_legend([{"label": "A"}], layout="diagonal")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
