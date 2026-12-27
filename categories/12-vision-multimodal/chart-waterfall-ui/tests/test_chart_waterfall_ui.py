"""Tests for chart-waterfall-ui plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_waterfall_ui as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

STEPS = [
    {"label": "Start", "value": 100, "kind": "total"},
    {"label": "New Sales", "value": 45},
    {"label": "Expansion", "value": 15},
    {"label": "Churn", "value": -20},
    {"label": "End", "kind": "total"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-waterfall-ui"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_waterfall_steps() -> None:
    res = mod.compute_waterfall_steps(STEPS)
    assert res["starting_value"] == 100.0
    assert res["ending_total"] == 140.0
    assert res["net_change"] == 40.0


def test_verify_bridge_reconciliation() -> None:
    ok = mod.verify_bridge_reconciliation(STEPS[:-1] + [{"label": "End", "value": 140, "kind": "total"}])
    assert ok["reconciled"] is True

    bad = mod.verify_bridge_reconciliation(STEPS[:-1] + [{"label": "End", "value": 150, "kind": "total"}])
    assert bad["reconciled"] is False
    assert bad["mismatches"][0]["variance"] == 10.0


def test_find_variance_drivers() -> None:
    d = mod.find_variance_drivers(STEPS, top_k=2)
    assert d["top_positive"][0]["label"] == "New Sales"
    assert d["top_negative"][0]["label"] == "Churn"


def test_render_waterfall_svg_accessible() -> None:
    res = mod.render_waterfall_svg(STEPS, title="ARR <Q1>", unit="k", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Q1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_export_waterfall_markdown() -> None:
    md = mod.export_waterfall_markdown(STEPS)
    assert "| New Sales |" in md["markdown"]
    assert "| Churn |" in md["markdown"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_waterfall_steps", {"steps": []})["ok"] is False
    assert mod.handle_tool("render_waterfall_svg", {"steps": STEPS, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"steps": STEPS})
    assert mod.main(["--tool", "compute_waterfall_steps", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["ending_total"] == 140.0
