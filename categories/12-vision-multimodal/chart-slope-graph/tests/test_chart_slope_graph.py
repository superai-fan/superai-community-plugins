"""Tests for chart-slope-graph plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_slope_graph as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ITEMS = [
    {"label": "Alpha", "before": 60, "after": 85},
    {"label": "Beta", "before": 75, "after": 70},
    {"label": "Gamma", "before": 50, "after": 50},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-slope-graph"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_slope_metrics() -> None:
    res = mod.compute_slope_metrics(ITEMS)
    assert res["biggest_gainer"] == "Alpha"
    assert res["biggest_decliner"] == "Beta"


def test_find_rank_swaps() -> None:
    sw = mod.find_rank_swaps(ITEMS)
    assert sw["swap_count"] == 1
    assert sw["swaps"][0] == {"winner": "Alpha", "overtook": "Beta"}


def test_render_slopegraph_svg() -> None:
    res = mod.render_slopegraph_svg(ITEMS, title="Q1 <vs> Q2", before_label="Q1", after_label="Q2", theme="dark")
    assert res["accessible"] is True
    assert "&lt;vs&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_render_dumbbell_svg() -> None:
    res = mod.render_dumbbell_svg(ITEMS, before_label="v1", after_label="v2", theme="light")
    assert res["accessible"] is True
    ET.fromstring(res["svg"])


def test_export_slope_markdown() -> None:
    md = mod.export_slope_markdown(ITEMS, "2025", "2026")
    assert "| Alpha |" in md["markdown"]
    assert "2025" in md["markdown"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_slope_metrics", {"items": []})["ok"] is False
    assert mod.handle_tool("render_slopegraph_svg", {"items": ITEMS, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"items": ITEMS})
    assert mod.main(["--tool", "find_rank_swaps", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["swap_count"] == 1
