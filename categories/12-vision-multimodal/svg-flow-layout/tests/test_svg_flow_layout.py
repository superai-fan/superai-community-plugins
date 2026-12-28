"""Tests for svg-flow-layout plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_flow_layout as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

NODES = [
    {"id": "s", "label": "Start", "shape": "pill"},
    {"id": "a", "label": "Parse"},
    {"id": "b", "label": "Check", "shape": "diamond"},
    {"id": "e", "label": "Done", "shape": "pill"},
]
EDGES = [
    {"from": "s", "to": "a"},
    {"from": "a", "to": "b"},
    {"from": "b", "to": "e", "label": "ok"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-flow-layout"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_assign_layers_and_cycle_handling() -> None:
    res = mod.assign_layers(NODES, EDGES)
    assert res["layer_count"] == 4
    assert res["feedback_edges"] == []

    cyc = mod.assign_layers(["a", "b", "c"], [["a", "b"], ["b", "c"], ["c", "a"]])
    assert len(cyc["feedback_edges"]) == 1


def test_minimize_crossings() -> None:
    nodes = ["a1", "a2", "b1", "b2"]
    edges = [["a1", "b2"], ["a2", "b1"]]
    res = mod.minimize_crossings(nodes, edges, sweeps=4)
    assert res["crossings_before"] >= 1
    assert res["crossings_after"] == 0


def test_compute_dag_layout_tb_and_lr() -> None:
    tb = mod.compute_dag_layout(NODES, EDGES, direction="TB")
    assert tb["layer_count"] == 4 and tb["width"] > 0 and tb["height"] > 0

    lr = mod.compute_dag_layout(NODES, EDGES, direction="LR")
    assert lr["edges"][0]["x2"] > lr["edges"][0]["x1"]


def test_render_flow_svg_accessible() -> None:
    res = mod.render_flow_svg(NODES, EDGES, direction="LR", theme="dark", title="Flow <v1>")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_analyze_dag_structure() -> None:
    st = mod.analyze_dag_structure(NODES + ["iso"], EDGES)
    assert st["sources"] == ["s"]
    assert st["sinks"] == ["e"]
    assert st["isolated"] == ["iso"]
    assert st["has_cycle"] is False


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("assign_layers", {"nodes": [], "edges": []})["ok"] is False
    assert mod.handle_tool("assign_layers", {"nodes": ["a"], "edges": [["a", "missing"]]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"nodes": NODES, "edges": EDGES})
    assert mod.main(["--tool", "analyze_dag_structure", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["depth"] == 4
