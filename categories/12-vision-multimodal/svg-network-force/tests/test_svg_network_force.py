"""Tests for svg-network-force plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_network_force as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

NODES = ["A", "B", "C", "D", "E", "F"]
LINKS = [
    ["A", "B"], ["B", "C"], ["C", "A"],
    ["D", "E"], ["E", "F"], ["F", "D"],
    ["C", "D"],
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-network-force"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_force_layout_deterministic() -> None:
    a = mod.compute_force_layout(NODES, LINKS, seed=7)
    b = mod.compute_force_layout(NODES, LINKS, seed=7)
    assert a["nodes"] == b["nodes"]
    assert len(a["nodes"]) == 6


def test_compute_network_metrics() -> None:
    m = mod.compute_network_metrics(NODES, LINKS)
    assert m["node_count"] == 6
    assert m["edge_count"] == 7
    assert m["component_count"] == 1
    assert m["avg_clustering"] > 0.5


def test_detect_clusters_lpa() -> None:
    cl = mod.detect_clusters_lpa(NODES, LINKS)
    assert cl["cluster_count"] >= 2
    assert cl["clusters"]["A"] == cl["clusters"]["B"]


def test_render_network_svg_accessible() -> None:
    res = mod.render_network_svg(NODES, LINKS, title="Mesh <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_export_graph_json() -> None:
    res = mod.export_graph_json(NODES, LINKS)
    assert len(res["nodes"]) == 6
    assert all("cluster" in nd and "x" in nd for nd in res["nodes"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_force_layout", {"nodes": [], "links": []})["ok"] is False
    assert mod.handle_tool("compute_network_metrics", {"nodes": ["A"], "links": [["A", "Z"]]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"nodes": NODES, "links": LINKS})
    assert mod.main(["--tool", "compute_network_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["edge_count"] == 7
