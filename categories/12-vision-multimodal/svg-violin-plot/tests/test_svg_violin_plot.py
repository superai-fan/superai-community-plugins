"""Tests for svg-violin-plot plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_violin_plot as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

GROUPS = {
    "Fast": [10, 11, 12, 14, 15, 18],
    "Balanced": [15, 18, 20, 21, 24, 28],
    "Slow": [28, 32, 35, 36, 40, 48],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-violin-plot"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_group_stats() -> None:
    res = mod.compute_group_stats(GROUPS)
    assert res["group_count"] == 3
    assert res["groups"]["Fast"]["median"] == 13.0
    assert res["groups"]["Slow"]["max"] == 48.0


def test_estimate_violin_kde() -> None:
    kde = mod.estimate_violin_kde(GROUPS, grid_points=24)
    assert len(kde["curves"]["Fast"]) == 24
    assert max(p["norm"] for p in kde["curves"]["Fast"]) == 1.0


def test_compare_group_distributions() -> None:
    cmp = mod.compare_group_distributions(GROUPS)
    assert cmp["ordered_by_median"] == ["Fast", "Balanced", "Slow"]
    assert len(cmp["pairs"]) == 3


def test_export_violin_markdown() -> None:
    md = mod.export_violin_markdown(GROUPS)
    assert "| Fast | 6 |" in md["markdown"]


def test_render_violin_svg_accessible() -> None:
    res = mod.render_violin_svg(GROUPS, title="Latency <ms>", theme="dark", show_mean=True)
    assert res["accessible"] is True
    assert "&lt;ms&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_group_stats", {"groups": {}})["ok"] is False
    assert mod.handle_tool("compute_group_stats", {"groups": {"One": [5]}})["ok"] is False
    assert mod.handle_tool("render_violin_svg", {"groups": GROUPS, "theme": "chalk"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"groups": GROUPS})
    assert mod.main(["--tool", "compute_group_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["group_count"] == 3
