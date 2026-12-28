"""Tests for svg-chord-lite plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_chord_lite as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

FLOWS = [
    {"source": "Search", "target": "Landing", "value": 80},
    {"source": "Social", "target": "Landing", "value": 40},
    {"source": "Landing", "target": "Signup", "value": 70},
    {"source": "Landing", "target": "Bounce", "value": 50},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-chord-lite"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_flow_summary() -> None:
    res = mod.compute_flow_summary(FLOWS)
    assert res["node_count"] == 5
    assert res["total_volume"] == 240.0
    assert res["top_flows"][0]["source"] == "Search"


def test_detect_flow_leaks() -> None:
    ok = mod.detect_flow_leaks(FLOWS)
    assert ok["balanced"] is True

    leaky = [{"source": "A", "target": "B", "value": 100}, {"source": "B", "target": "C", "value": 75}]
    bad = mod.detect_flow_leaks(leaky)
    assert bad["balanced"] is False
    assert bad["leaks"][0]["kind"] == "loss"
    assert bad["leaks"][0]["delta"] == 25.0


def test_filter_small_flows() -> None:
    res = mod.filter_small_flows(FLOWS, min_value=45)
    assert res["collapsed_count"] == 1
    assert any(f["target"] == "Other" for f in res["flows"])


def test_compute_sankey_layout() -> None:
    lay = mod.compute_sankey_layout(FLOWS)
    assert lay["column_count"] == 3
    assert len(lay["ribbons"]) == 4


def test_render_sankey_svg_light_and_dark() -> None:
    res = mod.render_sankey_svg(FLOWS, title="Traffic <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])

    light = mod.render_sankey_svg(FLOWS, theme="light")
    ET.fromstring(light["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_flow_summary", {"flows": []})["ok"] is False
    assert mod.handle_tool("compute_flow_summary", {"flows": [{"source": "A", "target": "A", "value": 5}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"flows": FLOWS})
    assert mod.main(["--tool", "compute_flow_summary", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["flow_count"] == 4
