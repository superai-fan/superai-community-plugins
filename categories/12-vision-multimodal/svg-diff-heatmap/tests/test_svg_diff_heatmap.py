"""Tests for svg-diff-heatmap plugin."""

from __future__ import annotations

import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_diff_heatmap as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

MAT_A = [[1.0, 2.0, 0.0], [3.0, 4.0, 5.0]]
MAT_B = [[1.0, 3.5, 0.0], [2.0, 4.0, 8.0]]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-diff-heatmap"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_matrix_stats_and_diff() -> None:
    res = mod.compute_matrix_stats(MAT_A, compare_with=MAT_B)
    assert res["shape"] == [2, 3]
    assert res["min"] == 0.0 and res["max"] == 5.0
    assert res["diff"]["changed_cells"] == 3
    assert res["diff"]["max_abs_diff"] == 3.0


def test_render_heatmap_svg_colormaps() -> None:
    for cmap in ("viridis", "plasma", "blues", "coolwarm", "rdbu"):
        res = mod.render_heatmap_svg(MAT_A, row_labels=["r1", "r2"], col_labels=["c1", "c2", "c3"], colormap=cmap, title="Map <1>")
        assert res["accessible"] is True
        assert "&lt;1&gt;" in res["svg"]
        assert "<script" not in res["svg"].lower()
        ET.fromstring(res["svg"])


def test_render_diff_heatmap_svg() -> None:
    res = mod.render_diff_heatmap_svg(MAT_A, MAT_B, diff_threshold=1.5, theme="dark")
    assert res["flagged_cells"] == 2
    assert "Diff (B - A)" in res["svg"]
    ET.fromstring(res["svg"])


def test_normalize_matrix_methods() -> None:
    mm = mod.normalize_matrix(MAT_A, method="minmax")
    assert mm["matrix"][0][2] == 0.0 and mm["matrix"][1][2] == 1.0

    zs = mod.normalize_matrix(MAT_A, method="zscore")
    assert math.isclose(sum(v for row in zs["matrix"] for v in row), 0.0, abs_tol=1e-4)

    rs = mod.normalize_matrix(MAT_A, method="row_sum")
    assert math.isclose(sum(rs["matrix"][0]), 1.0, abs_tol=1e-4)


def test_find_hotspots() -> None:
    top = mod.find_hotspots(MAT_A, top_k=2, mode="max")
    assert top["hotspots"][0]["value"] == 5.0
    diff_top = mod.find_hotspots(MAT_A, compare_with=MAT_B, top_k=2)
    assert diff_top["is_diff"] is True
    assert diff_top["hotspots"][0]["value"] == 3.0


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_matrix_stats", {"matrix": [[1, 2], [3]]})["ok"] is False
    assert mod.handle_tool("render_heatmap_svg", {"matrix": MAT_A, "colormap": "rainbow"})["ok"] is False
    assert mod.handle_tool("render_diff_heatmap_svg", {"matrix_a": MAT_A, "matrix_b": [[1]]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"matrix": MAT_A})
    assert mod.main(["--tool", "compute_matrix_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["shape"] == [2, 3]
