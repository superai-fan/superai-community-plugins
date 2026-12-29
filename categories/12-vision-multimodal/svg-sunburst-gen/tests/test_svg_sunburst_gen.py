"""Tests for svg-sunburst-gen plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_sunburst_gen as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

TREE = {
    "name": "Budget",
    "children": [
        {"name": "Eng", "children": [{"name": "API", "value": 45}, {"name": "DB", "value": 25}]},
        {"name": "Ops", "value": 27},
        {"name": "Misc", "value": 3},
    ],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-sunburst-gen"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_sunburst_arcs() -> None:
    res = mod.compute_sunburst_arcs(TREE)
    assert res["total"] == 100.0
    assert res["max_depth"] == 2
    assert res["arc_count"] == 5


def test_compute_hierarchy_summary() -> None:
    s = mod.compute_hierarchy_summary(TREE)
    assert s["leaf_count"] == 4
    assert s["top_branches"][0]["name"] == "Eng"


def test_prune_small_branches() -> None:
    p = mod.prune_small_branches(TREE, min_share=0.05)
    assert p["collapsed_count"] == 1
    assert any(c["name"] == "Other" for c in p["root"]["children"])


def test_export_sunburst_table() -> None:
    t = mod.export_sunburst_table(TREE)
    assert t["row_count"] == 5


def test_render_sunburst_svg_accessible() -> None:
    res = mod.render_sunburst_svg(TREE, title="Spend <Q2>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Q2&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_sunburst_arcs", {"root": {"name": "Z", "value": 0}})["ok"] is False
    assert mod.handle_tool("render_sunburst_svg", {"root": TREE, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"root": TREE})
    assert mod.main(["--tool", "compute_hierarchy_summary", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total"] == 100.0
