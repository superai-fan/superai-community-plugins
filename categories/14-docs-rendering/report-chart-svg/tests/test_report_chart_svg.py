"""Unit tests for report-chart-svg plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.report_chart_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_bar_chart,
    render_donut_chart,
    render_line_area_chart,
    render_scatter_chart,
)


def _assert_valid_svg(svg: str) -> None:
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert "http://www.w3.org/2000/svg" in root.tag


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-report-chart-svg"
    assert {t["name"] for t in TOOL_SPEC} == {
        "render_bar_chart",
        "render_line_area_chart",
        "render_donut_chart",
        "render_scatter_chart",
    }


def test_render_grouped_bar_chart_vertical_and_dark() -> None:
    res = render_bar_chart(
        labels=["Q1", "Q2", "Q3"],
        series=[
            {"name": "2025", "values": [120, 150, 180]},
            {"name": "2026", "values": [140, 195, -25]},
        ],
        title="Revenue <USD>",
        subtitle="YoY Comparison",
        theme="dark",
    )
    assert res["chart_type"] == "grouped_bar"
    _assert_valid_svg(res["svg"])
    assert "Revenue &lt;USD&gt;" in res["svg"]
    assert "#0f172a" in res["svg"]


def test_render_horizontal_bar_chart() -> None:
    res = render_bar_chart(
        labels=["Alpha", "Beta"],
        series=[{"name": "Latency", "values": [42.5, 19.0]}],
        orientation="horizontal",
        theme="slate",
    )
    assert res["chart_type"] == "bar"
    _assert_valid_svg(res["svg"])
    assert "Alpha" in res["svg"] and "42.5" in res["svg"]


def test_render_line_and_stacked_smooth_area_chart() -> None:
    line_res = render_line_area_chart(
        labels=["Mon", "Tue", "Wed", "Thu"],
        series=[{"name": "Users", "values": [10, 25, 18, 40]}],
        mode="line",
    )
    _assert_valid_svg(line_res["svg"])
    assert "<circle" in line_res["svg"]

    area_res = render_line_area_chart(
        labels=["Mon", "Tue", "Wed", "Thu"],
        series=[
            {"name": "Web", "values": [10, 20, 25, 30]},
            {"name": "API", "values": [5, 12, 15, 22]},
        ],
        mode="area",
        stacked=True,
        smooth=True,
        theme="dark",
    )
    _assert_valid_svg(area_res["svg"])
    assert "linearGradient" in area_res["svg"]
    assert " C " in area_res["svg"]


def test_render_donut_and_single_slice_pie() -> None:
    donut = render_donut_chart(
        slices=[{"label": "Cloud", "value": 65}, {"label": "Edge", "value": 35}],
        center_label="Total Units",
    )
    _assert_valid_svg(donut["svg"])
    assert donut["total"] == 100.0
    assert "65.0%" in donut["svg"]

    pie = render_donut_chart(slices=[{"label": "All", "value": 42}], inner_ratio=0.0)
    _assert_valid_svg(pie["svg"])
    assert pie["chart_type"] == "pie"
    assert "<circle" in pie["svg"]


def test_render_donut_zero_total_and_invalid_ratio() -> None:
    zero_res = render_donut_chart(slices=[{"label": "Empty", "value": 0}])
    _assert_valid_svg(zero_res["svg"])
    with pytest.raises(ValueError, match="inner_ratio"):
        render_donut_chart(slices=[{"label": "A", "value": 1}], inner_ratio=0.95)


def test_render_scatter_chart_with_ols_trendline() -> None:
    res = render_scatter_chart(
        series=[
            {"name": "Linear", "points": [{"x": 1, "y": 2}, {"x": 2, "y": 4}, {"x": 3, "y": 6}, {"x": 4, "y": 8}]},
            {"name": "Alt", "points": [{"x": 1, "y": 2.1, "size": 8}, {"x": 3, "y": 5.9, "size": 6}]},
        ],
        show_trendline=True,
        x_label="Input",
        y_label="Output",
    )
    _assert_valid_svg(res["svg"])
    assert res["regression"] is not None
    assert res["regression"]["r_squared"] > 0.99
    assert "R² =" in res["svg"]


def test_bar_chart_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        render_bar_chart(labels=[], series=[])
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_bar_chart(labels=["A"], series=[{"name": "S", "values": [1]}], theme="invalid")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_chart", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("render_donut_chart", {"slices": [{"label": "A", "value": 10}, {"label": "B", "value": 30}]})
    _assert_valid_svg(out["svg"])
