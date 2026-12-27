"""Tests for chart-boxplot-svg plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_boxplot_svg as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

GROUPS = [
    {"name": "Alpha", "values": [10, 12, 13, 14, 15, 16, 40]},
    {"name": "Beta", "values": [20, 22, 24, 25, 26, 28, 30]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-boxplot-svg"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_boxplot_stats_and_outliers() -> None:
    res = mod.compute_boxplot_stats(GROUPS)
    assert res["group_count"] == 2
    alpha = res["groups"][0]
    assert alpha["median"] == 14.0
    assert alpha["outlier_count"] == 1
    assert alpha["outliers"] == [40.0]


def test_compare_groups() -> None:
    res = mod.compare_groups(GROUPS)
    assert res["highest_median"] == "Beta"
    assert res["pairwise_shifts"][0]["median_delta"] > 0


def test_detect_skew_and_spread() -> None:
    res = mod.detect_skew_and_spread([
        {"name": "Right", "values": [1, 1, 1, 2, 2, 5, 10]},
        {"name": "Sym", "values": [10, 12, 14, 16, 18]},
    ])
    assert res["groups"][0]["skew_class"] == "right_skewed"
    assert res["groups"][1]["skew_class"] == "symmetric"


def test_render_boxplot_svg_accessible() -> None:
    res = mod.render_boxplot_svg(GROUPS, title="Latency <ms>", theme="dark", show_strip=True, show_mean=True)
    assert res["accessible"] is True
    assert "&lt;ms&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_export_summary_table() -> None:
    res = mod.export_summary_table(GROUPS)
    assert "| Alpha |" in res["markdown"]
    assert "| Beta |" in res["markdown"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_boxplot_stats", {"groups": []})["ok"] is False
    assert mod.handle_tool("render_boxplot_svg", {"groups": GROUPS, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"groups": GROUPS})
    assert mod.main(["--tool", "compute_boxplot_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["group_count"] == 2
