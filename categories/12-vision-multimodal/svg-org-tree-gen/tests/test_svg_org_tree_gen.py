"""Tests for svg-org-tree-gen plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_org_tree_gen as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ORG = {
    "id": "ceo",
    "label": "CEO",
    "role": "Executive",
    "children": [
        {
            "id": "cto",
            "label": "CTO",
            "role": "Tech",
            "children": [
                {"id": "eng1", "label": "Core Eng"},
                {"id": "eng2", "label": "AI Eng"},
            ],
        },
        {"id": "cfo", "label": "CFO", "role": "Finance"},
    ],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-org-tree-gen"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_tree_metrics() -> None:
    m = mod.compute_tree_metrics(ORG)
    assert m["node_count"] == 5
    assert m["leaf_count"] == 3
    assert m["max_depth"] == 2
    assert m["max_branching"] == 2


def test_compute_tidy_layout_with_collapse() -> None:
    full = mod.compute_tidy_layout(ORG)
    assert full["node_count"] == 5

    collapsed = mod.compute_tidy_layout(ORG, max_depth=1)
    assert collapsed["node_count"] == 3
    cto_node = next(n for n in collapsed["nodes"] if n["id"] == "cto")
    assert cto_node["collapsed"] is True
    assert cto_node["hidden_descendants"] == 2


def test_find_tree_path() -> None:
    res = mod.find_tree_path(ORG, "eng2")
    assert res["found"] is True
    assert res["breadcrumb"] == "CEO > CTO > AI Eng"
    miss = mod.find_tree_path(ORG, "nobody")
    assert miss["found"] is False


def test_flatten_tree_table() -> None:
    flat = mod.flatten_tree_table(ORG, max_depth=1)
    assert flat["row_count"] == 3
    assert any(r["collapsed"] for r in flat["rows"])


def test_render_org_tree_svg_accessible() -> None:
    res = mod.render_org_tree_svg(ORG, title="Org <2026>", max_depth=1, theme="dark")
    assert res["accessible"] is True
    assert "&lt;2026&gt;" in res["svg"]
    assert "+2" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_tree_metrics", {"root": "bad"})["ok"] is False
    assert mod.handle_tool("render_org_tree_svg", {"root": ORG, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"root": ORG})
    assert mod.main(["--tool", "compute_tree_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["node_count"] == 5
