"""Unit tests for svg-radar-chart plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_radar_chart import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_two_series,
    compute_radar_metrics,
    handle_tool_call,
    main,
    render_radar_markdown,
    render_radar_svg,
)

AXES = ["Speed", "Reliability", "Cost", "Docs", "Security"]
SERIES = [
    {"name": "Model A", "values": [80, 90, 60, 85, 92]},
    {"name": "Model B", "values": [95, 75, 88, 70, 80]},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-radar-chart"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_radar_metrics",
        "render_radar_svg",
        "render_radar_markdown",
        "compare_two_series",
    }


def test_compute_radar_metrics() -> None:
    res = compute_radar_metrics(AXES, SERIES, max_value=100)
    assert res["axis_count"] == 5
    assert res["series_count"] == 2
    assert res["leader"] in {"Model A", "Model B"}
    assert res["series"][0]["mean_value"] >= res["series"][1]["mean_value"]


def test_render_radar_svg_valid_and_escaped() -> None:
    out = render_radar_svg(AXES, SERIES, title="A <vs> B", max_value=100, theme="dark")
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")
    assert "A &lt;vs&gt; B" in out["svg"]
    assert "<title>Model A - Speed: 80</title>" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_radar_svg_light_theme() -> None:
    out = render_radar_svg(AXES, SERIES, theme="light", rings=5)
    assert ET.fromstring(out["svg"]).tag.endswith("svg")


def test_render_radar_markdown() -> None:
    out = render_radar_markdown(AXES, SERIES, title="Benchmarks")
    assert "# Benchmarks" in out["markdown"]
    assert "| Speed | 80 | 95 | Model B |" in out["markdown"]


def test_compare_two_series() -> None:
    cmp_res = compare_two_series(AXES, SERIES[0], SERIES[1])
    assert cmp_res["wins"] == 2
    assert cmp_res["losses"] == 3
    assert cmp_res["ties"] == 0


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="at least 3"):
        compute_radar_metrics(["A", "B"], [{"name": "X", "values": [1, 2]}])
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_radar_svg(AXES, SERIES, theme="neon")
    with pytest.raises(ValueError, match="rings must be"):
        render_radar_svg(AXES, SERIES, rings=1)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_radar_metrics", {"axes": AXES, "series": SERIES})
    assert res["series_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
