"""Tests for svg-bullet-gauge plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_bullet_gauge as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

KPIS = [
    {"label": "Revenue", "actual": 270, "target": 250, "ranges": [150, 225, 300], "unit": "k"},
    {"label": "NPS", "actual": 52, "target": 60, "ranges": [30, 55, 100]},
    {"label": "Uptime", "actual": 85, "target": 99, "ranges": [90, 95, 100], "unit": "%"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-bullet-gauge"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_kpi_status() -> None:
    ev = mod.evaluate_kpi_status("Revenue", 270, 250, [150, 225, 300], unit="k")
    assert ev["status"] == "good"
    assert ev["on_target"] is True
    assert ev["attainment_pct"] == 108.0


def test_batch_evaluate_kpis() -> None:
    b = mod.batch_evaluate_kpis(KPIS)
    assert b["total"] == 3
    assert b["band_counts"] == {"poor": 1, "satisfactory": 1, "good": 1}


def test_render_bullet_svg() -> None:
    res = mod.render_bullet_svg("Sales <Q1>", 270, 250, [150, 225, 300], unit="k", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Q1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_render_radial_gauge_svg() -> None:
    res = mod.render_radial_gauge_svg("SLA", 85, 95, [80, 90, 100], unit="%", theme="light")
    assert res["status"] == "satisfactory"
    ET.fromstring(res["svg"])


def test_render_kpi_strip_svg() -> None:
    res = mod.render_kpi_strip_svg(KPIS, title="Executive Strip", theme="dark")
    assert res["total"] == 3
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_kpi_status", {"label": "X", "actual": 10, "target": 10, "ranges": [5, 2, 10]})["ok"] is False
    assert mod.handle_tool("render_bullet_svg", {"label": "X", "actual": 10, "target": 10, "ranges": [1, 2, 3], "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"label": "NPS", "actual": 68, "target": 65, "ranges": [30, 60, 100]})
    assert mod.main(["--tool", "evaluate_kpi_status", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["status"] == "good"
