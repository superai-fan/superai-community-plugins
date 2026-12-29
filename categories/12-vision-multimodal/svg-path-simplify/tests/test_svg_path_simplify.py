"""Tests for svg-path-simplify plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_path_simplify as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

NOISY_LINE = "M 0 0 L 10 0.2 L 20 0.1 L 30 -0.1 L 40 0 L 40 15 L 40 30 L 20 30.1 L 0 30 Z"
RECT_PATH = "M0,0 H100 V50 h-100 Z"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-path-simplify"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_svg_path_hvz() -> None:
    parsed = mod.parse_svg_path(RECT_PATH)
    assert parsed["subpath_count"] == 1
    assert parsed["vertex_count"] == 4
    assert parsed["subpaths"][0]["closed"] is True
    assert parsed["subpaths"][0]["points"] == [[0.0, 0.0], [100.0, 0.0], [100.0, 50.0], [0.0, 50.0]]


def test_measure_path_geometry_rect() -> None:
    m = mod.measure_path_geometry(RECT_PATH)
    assert m["total_length"] == 300.0
    assert m["closed_area"] == 5000.0
    assert m["bbox"]["width"] == 100.0
    assert m["bbox"]["height"] == 50.0


def test_simplify_path_rdp() -> None:
    res = mod.simplify_path_rdp(NOISY_LINE, epsilon=0.5, precision=1)
    assert res["kept_vertices"] < res["original_vertices"]
    assert res["kept_vertices"] == 4
    assert res["byte_savings"] > 0
    assert res["max_deviation"] <= 0.5


def test_quantize_path_precision() -> None:
    raw = "M 0.0000 0.0000 L 10.1234 0.0000 L 10.1234 20.5678"
    res = mod.quantize_path_precision(raw, precision=1, relative=True)
    assert res["byte_savings"] > 0
    assert "h" in res["d"] and "v" in res["d"]


def test_render_diff_svg_accessible() -> None:
    res = mod.render_diff_svg(NOISY_LINE, epsilon=0.5, title="Diff <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_svg_path", {"d": ""})["ok"] is False
    assert mod.handle_tool("parse_svg_path", {"d": "M0 0 C1 2 3 4 5 6"})["ok"] is False
    assert mod.handle_tool("simplify_path_rdp", {"d": RECT_PATH, "epsilon": -1})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"d": RECT_PATH})
    assert mod.main(["--tool", "measure_path_geometry", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["closed_area"] == 5000.0
