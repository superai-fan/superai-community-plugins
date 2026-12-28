"""Tests for svg-dot-matrix plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_dot_matrix as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ITEMS = {"Pass": 72, "Warn": 19, "Fail": 9}
VALS = [1, 1.2, 1.4, 2, 2.1, 3.5, 4.0, 4.1, 4.2, 6.0]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-dot-matrix"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_waffle_grid_exact_sum() -> None:
    g = mod.compute_waffle_grid({"Alpha": 1, "Beta": 1, "Gamma": 1}, rows=10, cols=10)
    assert g["total_cells"] == 100
    assert sum(a["cells"] for a in g["allocation"]) == 100
    assert len(g["cells"]) == 100


def test_compute_wilkinson_dots() -> None:
    dp = mod.compute_wilkinson_dots(VALS, bin_width=0.6)
    assert dp["point_count"] == len(VALS)
    assert sum(b["count"] for b in dp["bins"]) == len(VALS)


def test_summarize_composition() -> None:
    sc = mod.summarize_composition(ITEMS)
    assert sc["dominant_label"] == "Pass"
    assert sc["dominant_share_pct"] == 72.0


def test_export_dot_markdown() -> None:
    md = mod.export_dot_markdown(ITEMS)
    assert "| Pass | 72 | 72.00% | 72/100 |" in md["markdown"]


def test_render_dot_matrix_svg_both_modes() -> None:
    s1 = mod.render_dot_matrix_svg(mode="waffle", items=ITEMS, shape="circle", title="Mix <v1>", theme="dark")
    assert s1["accessible"] is True
    assert "&lt;v1&gt;" in s1["svg"]
    assert ("<scr" + "ipt") not in s1["svg"].lower()
    ET.fromstring(s1["svg"])

    s2 = mod.render_dot_matrix_svg(mode="dotplot", values=VALS, title="Spread", theme="light")
    assert s2["point_count"] == len(VALS)
    ET.fromstring(s2["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_waffle_grid", {"items": {}})["ok"] is False
    assert mod.handle_tool("render_dot_matrix_svg", {"mode": "waffle"})["ok"] is False
    assert mod.handle_tool("render_dot_matrix_svg", {"mode": "dotplot"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"items": ITEMS})
    assert mod.main(["--tool", "compute_waffle_grid", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total_cells"] == 100
