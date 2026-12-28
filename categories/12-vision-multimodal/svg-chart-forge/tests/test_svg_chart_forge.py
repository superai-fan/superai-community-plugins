"""Tests for svg-chart-forge plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_chart_forge as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-chart-forge"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True


def test_bar_chart_vertical_and_horizontal() -> None:
    series = [{"name": "A", "values": [10, 25, -5]}, {"name": "B", "values": [15, 18, 8]}]
    v = mod.render_bar_chart(["Q1", "Q2", "Q3"], series, title="Sales <Q1>", show_values=True)
    assert v["chart_type"] == "bar"
    assert v["accessible"] is True
    assert "<script" not in v["svg"].lower()
    assert "&lt;Q1&gt;" in v["svg"]
    assert 'role="img"' in v["svg"]
    ET.fromstring(v["svg"])

    h = mod.render_bar_chart(["Alpha", "Beta"], [{"name": "Score", "values": [40, 80]}], orientation="horizontal", theme="dark")
    assert h["chart_type"] == "horizontal_bar"
    assert h["theme"] == "dark"
    ET.fromstring(h["svg"])


def test_line_chart_with_area_and_single_point() -> None:
    res = mod.render_line_chart(
        ["Jan", "Feb", "Mar", "Apr"],
        [{"name": "CPU", "values": [20, 45, 38, 72]}, {"name": "Mem", "values": [50, 55, 60, 58]}],
        show_area=True,
        subtitle="Cluster usage",
    )
    assert res["chart_type"] == "line"
    assert res["series_count"] == 2
    assert "fill-opacity" in res["svg"]
    ET.fromstring(res["svg"])

    single = mod.render_line_chart(["Only"], [{"values": [42]}], show_area=True)
    ET.fromstring(single["svg"])


def test_scatter_chart_grouping_and_bubble() -> None:
    pts = [
        {"x": 1.0, "y": 2.5, "size": 6, "group": "G1", "label": "P1"},
        {"x": 3.2, "y": 4.8, "size": 10, "group": "G2", "label": "P2"},
        {"x": 2.1, "y": 3.0, "group": "G1"},
    ]
    res = mod.render_scatter_chart(pts, title="Cluster Plot", x_label="Latency", y_label="Throughput")
    assert res["chart_type"] == "scatter"
    assert res["series_count"] == 2
    assert "Latency" in res["svg"]
    ET.fromstring(res["svg"])


def test_pie_and_donut_including_single_slice() -> None:
    pie = mod.render_pie_chart([{"label": "A", "value": 30}, {"label": "B", "value": 70}])
    assert pie["chart_type"] == "pie"
    assert "70.0%" in pie["svg"]
    ET.fromstring(pie["svg"])

    donut = mod.render_pie_chart([{"label": "Only", "value": 100}], donut_ratio=0.55, theme="dark")
    assert donut["chart_type"] == "donut"
    assert "<circle" in donut["svg"]
    ET.fromstring(donut["svg"])


def test_sparkline_variants() -> None:
    for variant in ("line", "area", "bar"):
        res = mod.render_sparkline([3, 7, 4, 9, 6], variant=variant, threshold=5.0, label="Trend")
        assert res["chart_type"] == "sparkline"
        assert "stroke-dasharray" in res["svg"]
        ET.fromstring(res["svg"])


def test_xml_escaping_prevents_injection() -> None:
    evil = '<tag attr="x">&'
    res = mod.render_bar_chart([evil], [{"name": evil, "values": [5]}], title=evil)
    assert "<tag" not in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors_and_envelope() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_bar_chart", {"labels": [], "series": []})["ok"] is False
    assert mod.handle_tool("render_pie_chart", {"items": [{"label": "Z", "value": 0}]})["ok"] is False
    assert mod.handle_tool("render_sparkline", {"values": [float("nan")]})["ok"] is False
    assert mod.handle_tool("render_line_chart", {"labels": ["a"], "series": [{"values": [1, 2]}]})["ok"] is False
    assert mod.handle_tool("render_pie_chart", {"items": [{"label": "A", "value": 1}], "donut_ratio": 0.99})["ok"] is False

    ok = mod.handle_tool("render_sparkline", {"values": [1, 2, 3]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "render_sparkline"


def test_cli_list_and_render(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"labels": ["A", "B"], "series": [{"name": "S", "values": [5, 10]}]})
    assert mod.main(["--tool", "render_bar_chart", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    ET.fromstring(out["result"]["svg"])
