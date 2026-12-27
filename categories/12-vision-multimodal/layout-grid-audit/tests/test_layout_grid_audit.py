"""Tests for layout-grid-audit plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import layout_grid_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

CLEAN_BOXES = [
    {"id": "a", "x": 16, "y": 16, "width": 120, "height": 80},
    {"id": "b", "x": 152, "y": 16, "width": 120, "height": 80},
    {"id": "c", "x": 288, "y": 16, "width": 120, "height": 80},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-layout-grid-audit"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_audit_spacing_grid_clean_and_dirty() -> None:
    ok = mod.audit_spacing_grid(CLEAN_BOXES, grid_unit=8)
    assert ok["score"] == 100 and ok["off_grid_count"] == 0

    dirty = [
        {"id": "s1", "x": 10.5, "y": 16, "width": 98, "height": 40},
        {"id": "s2", "x": 20, "y": 16, "width": 40, "height": 40},
    ]
    res = mod.audit_spacing_grid(dirty, grid_unit=8)
    codes = {i["code"] for i in res["issues"]}
    assert "sub_pixel" in codes
    assert "off_grid" in codes
    assert "overlap" in codes


def test_snap_to_grid() -> None:
    res = mod.snap_to_grid([{"id": "btn", "x": 15, "y": 19, "width": 98, "height": 34}], grid_unit=8, mode="nearest")
    assert res["changed_count"] == 1
    assert res["boxes"][0] == {"id": "btn", "x": 16, "y": 16, "width": 96, "height": 32}


def test_check_alignment_lines() -> None:
    boxes = [
        {"id": "a", "x": 16, "y": 16, "width": 100, "height": 40},
        {"id": "b", "x": 16, "y": 80, "width": 102, "height": 40},
    ]
    res = mod.check_alignment_lines(boxes, tolerance=3.0)
    assert res["aligned_edge_pairs"] >= 1
    assert res["near_miss_count"] >= 1


def test_measure_gutters() -> None:
    res = mod.measure_gutters(CLEAN_BOXES)
    assert res["horizontal"]["consistent"] is True
    assert res["horizontal"]["unique"] == [16.0]


def test_render_grid_audit_svg() -> None:
    dirty = [{"id": "bad <1>", "x": 13, "y": 16, "width": 80, "height": 40}]
    res = mod.render_grid_audit_svg(dirty, grid_unit=8, theme="dark")
    assert res["accessible"] is True
    assert res["off_grid_count"] == 1
    assert "&lt;1&gt;" in res["svg"]
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_spacing_grid", {"boxes": [], "grid_unit": 8})["ok"] is False
    assert mod.handle_tool("snap_to_grid", {"boxes": CLEAN_BOXES, "mode": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"boxes": CLEAN_BOXES, "grid_unit": 8})
    assert mod.main(["--tool", "audit_spacing_grid", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["score"] == 100
