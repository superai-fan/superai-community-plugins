"""Tests for svg-contour-grid plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_contour_grid as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

GRID = [
    [0, 1, 2, 1],
    [1, 3, 5, 2],
    [1, 4, 6, 2],
    [0, 1, 2, 0],
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-contour-grid"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_field_stats() -> None:
    st = mod.compute_field_stats(GRID, levels=4)
    assert st["min"] == 0.0 and st["max"] == 6.0
    assert len(st["auto_thresholds"]) == 4


def test_extract_contour_segments() -> None:
    res = mod.extract_contour_segments(GRID, thresholds=[2.5, 4.5])
    assert res["level_count"] == 2
    assert res["total_segments"] > 0


def test_sample_field_peaks_and_valleys() -> None:
    res = mod.sample_field_peaks(GRID)
    assert res["peak_count"] >= 1
    assert res["peaks"][0]["value"] == 6.0
    assert res["valley_count"] >= 1


def test_smooth_field_grid() -> None:
    sm = mod.smooth_field_grid(GRID, passes=2)
    assert sm["shape"] == [4, 4]
    assert sm["grid"][2][2] < 6.0


def test_render_contour_svg_accessible() -> None:
    res = mod.render_contour_svg(GRID, levels=4, palette="viridis", theme="dark", title="Surface <1>")
    assert res["accessible"] is True
    assert "&lt;1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_field_stats", {"grid": [[1]]})["ok"] is False
    assert mod.handle_tool("render_contour_svg", {"grid": GRID, "palette": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"grid": GRID})
    assert mod.main(["--tool", "sample_field_peaks", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["peaks"][0]["value"] == 6.0
