"""Tests for svg-pyramid-chart plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_pyramid_chart as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

BANDS = [
    {"label": "18-24", "left": 100, "right": 100},
    {"label": "25-34", "left": 120, "right": 200},
    {"label": "35-44", "left": 180, "right": 160},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-pyramid-chart"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_pyramid_stats() -> None:
    st = mod.compute_pyramid_stats(BANDS, left_label="Web", right_label="App")
    assert st["left_total"] == 400.0
    assert st["right_total"] == 460.0
    assert st["net_delta"] == 60.0
    assert 0.0 < st["symmetry_index"] <= 1.0


def test_detect_cohort_skew() -> None:
    res = mod.detect_cohort_skew(BANDS, skew_threshold=0.2, left_label="Web", right_label="App")
    assert res["most_skewed_band"] == "25-34"
    assert res["flagged_count"] == 1
    assert res["overall_leaning"] == "App"


def test_normalize_pyramid_mode() -> None:
    pct = mod.normalize_pyramid_mode(BANDS, mode="side_pct")
    assert round(sum(r["left"] for r in pct["rows"]), 1) == 100.0
    assert round(sum(r["right"] for r in pct["rows"]), 1) == 100.0


def test_export_pyramid_table() -> None:
    tbl = mod.export_pyramid_table(BANDS, left_label="Web", right_label="App")
    assert "| Band | Web | App |" in tbl["markdown"]
    assert len(tbl["rows"]) == 3


def test_render_pyramid_svg_accessible() -> None:
    res = mod.render_pyramid_svg(BANDS, left_label="Web", right_label="App", mode="total_pct", title="Users <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_pyramid_stats", {"bands": []})["ok"] is False
    assert mod.handle_tool("compute_pyramid_stats", {"bands": [["X", 0, 0]]})["ok"] is False
    assert mod.handle_tool("render_pyramid_svg", {"bands": BANDS, "theme": "paper"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"bands": BANDS, "left_label": "Web", "right_label": "App"})
    assert mod.main(["--tool", "compute_pyramid_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["net_delta"] == 60.0
