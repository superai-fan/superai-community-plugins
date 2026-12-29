"""Tests for svg-timeline-arc plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_timeline_arc as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

NODES = ["Spec", "Build", "Test", "Deploy"]
LINKS = [
    ["Spec", "Build"],
    ["Build", "Test"],
    ["Test", "Deploy"],
    ["Deploy", "Spec"],
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-timeline-arc"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_arc_metrics() -> None:
    m = mod.compute_arc_metrics(NODES, LINKS)
    assert m["forward_arcs"] == 3
    assert m["backward_arcs"] == 1
    assert m["max_span"] == 3


def test_find_long_range_arcs() -> None:
    res = mod.find_long_range_arcs(NODES, LINKS, min_span=2)
    assert res["count"] == 1
    assert res["arcs"][0]["span"] == 3


def test_reorder_linear_layout() -> None:
    scrambled = ["A", "D", "B", "C"]
    edges = [["A", "B"], ["B", "C"], ["C", "D"]]
    res = mod.reorder_linear_layout(scrambled, edges)
    assert res["span_after"] < res["span_before"]


def test_render_arc_svg_accessible() -> None:
    res = mod.render_arc_svg(NODES, LINKS, title="Flow <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_compute_arc_layout() -> None:
    lay = mod.compute_arc_layout(NODES, LINKS, spacing=90)
    assert len(lay["nodes"]) == 4
    assert len(lay["arcs"]) == 4


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_arc_metrics", {"nodes": [], "links": []})["ok"] is False
    assert mod.handle_tool("compute_arc_metrics", {"nodes": ["A"], "links": [["A", "missing"]]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"nodes": NODES, "links": LINKS})
    assert mod.main(["--tool", "compute_arc_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["arc_count"] == 4
