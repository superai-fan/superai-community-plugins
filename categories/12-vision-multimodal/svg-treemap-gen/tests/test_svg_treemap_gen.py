"""Tests for svg-treemap-gen plugin."""

from __future__ import annotations

import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_treemap_gen as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ITEMS = [
    {"label": "Compute", "value": 45, "group": "Infra"},
    {"label": "Storage", "value": 25, "group": "Infra"},
    {"label": "Models", "value": 20, "group": "AI"},
    {"label": "Network", "value": 8, "group": "Infra"},
    {"label": "Misc", "value": 2, "group": "Ops"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-treemap-gen"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_treemap_rects_area_conservation() -> None:
    res = mod.compute_treemap_rects(ITEMS, 400, 300, algorithm="squarified")
    assert res["rect_count"] == 5
    area_sum = sum(r["width"] * r["height"] for r in res["rects"])
    assert math.isclose(area_sum, 400 * 300, rel_tol=1e-2)


def test_compare_aspect_ratios() -> None:
    cmp_res = mod.compare_aspect_ratios(ITEMS, 400, 300)
    assert cmp_res["winner"] == "squarified"
    assert cmp_res["squarified"]["mean"] <= cmp_res["slice_and_dice"]["mean"]


def test_compute_hierarchy_totals() -> None:
    tree = {
        "name": "Budget",
        "children": [
            {"name": "Eng", "children": [{"name": "API", "value": 60}, {"name": "DB", "value": 40}]},
            {"name": "Design", "value": 25},
        ],
    }
    res = mod.compute_hierarchy_totals(tree)
    assert res["total"] == 125.0
    assert res["leaf_count"] == 3


def test_filter_top_groups() -> None:
    res = mod.filter_top_groups(ITEMS, min_share=0.05)
    assert res["collapsed_count"] == 1
    assert any(it["label"] == "Other" for it in res["items"])


def test_render_treemap_svg_accessible() -> None:
    res = mod.render_treemap_svg(ITEMS, title="Spend <Q1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Q1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_treemap_rects", {"items": [], "width": 100, "height": 100})["ok"] is False
    assert mod.handle_tool("compute_treemap_rects", {"items": [{"label": "Z", "value": -1}], "width": 100, "height": 100})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"items": ITEMS, "width": 300, "height": 200})
    assert mod.main(["--tool", "compute_treemap_rects", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["rect_count"] == 5
