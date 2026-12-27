"""Tests for box-layout-solver plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import box_layout_solver as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-box-layout-solver"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_solve_flex_grow_and_constraints() -> None:
    res = mod.solve_flex_layout(
        width=600,
        height=120,
        padding=10,
        gap=10,
        items=[
            {"id": "nav", "basis": 100},
            {"id": "main", "basis": 200, "grow": 1},
            {"id": "aside", "basis": 100, "grow": 1, "max_size": 150},
        ],
    )
    assert res["audit"]["valid"] is True
    assert res["overflow_px"] == 0.0
    by_id = {r["id"]: r for r in res["rects"]}
    assert by_id["aside"]["width"] == 150.0
    assert by_id["main"]["width"] > 200.0


def test_solve_flex_shrink_and_overflow() -> None:
    res = mod.solve_flex_layout(
        width=200,
        height=80,
        items=[
            {"id": "a", "basis": 150, "min_size": 120},
            {"id": "b", "basis": 150, "min_size": 120},
        ],
    )
    assert res["overflow_px"] > 0
    assert res["audit"]["valid"] is False


def test_solve_grid_2d_with_spans() -> None:
    res = mod.solve_grid_2d(
        width=400,
        height=200,
        columns=["100px", "1fr", "1fr"],
        rows=["50px", "1fr"],
        gap=10,
        padding=10,
        items=[
            {"id": "header", "row": 0, "col": 0, "col_span": 3},
            {"id": "side", "row": 1, "col": 0},
            {"id": "body", "row": 1, "col": 1, "col_span": 2},
        ],
    )
    assert res["audit"]["valid"] is True
    assert res["rects"][0]["width"] == 380.0


def test_audit_layout_rects_detects_issues() -> None:
    rects = [
        {"id": "zero", "x": 0, "y": 0, "width": 0, "height": 10},
        {"id": "a", "x": 0, "y": 0, "width": 60, "height": 40},
        {"id": "b", "x": 30, "y": 10, "width": 90, "height": 40},
    ]
    res = mod.audit_layout_rects(100, 100, rects)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "zero_area" in codes
    assert "overflow" in codes
    assert "overlap" in codes


def test_render_wireframe_svg() -> None:
    solved = mod.solve_flex_layout(400, 120, [{"id": "a", "basis": 100}, {"id": "b", "basis": 100, "grow": 1}], gap=10, padding=10)
    svg = mod.render_wireframe_svg(400, 120, solved["rects"], padding=10, theme="dark", title="Wire <1>")
    assert svg["accessible"] is True
    assert "&lt;1&gt;" in svg["svg"]
    ET.fromstring(svg["svg"])


def test_compare_viewports() -> None:
    items = [{"id": "a", "basis": 200, "min_size": 180}, {"id": "b", "basis": 200, "min_size": 180}]
    res = mod.compare_viewports([320, 480, 768], height=100, items=items, gap=10)
    assert 320.0 in res["failing_viewports"]
    assert 768.0 not in res["failing_viewports"]


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("solve_flex_layout", {"width": -1, "height": 100, "items": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"width": 300, "height": 100, "items": [{"id": "x", "basis": 100, "grow": 1}]})
    assert mod.main(["--tool", "solve_flex_layout", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["rects"][0]["width"] == 300.0
