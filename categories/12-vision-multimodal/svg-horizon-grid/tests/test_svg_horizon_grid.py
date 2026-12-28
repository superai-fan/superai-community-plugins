"""Tests for svg-horizon-grid plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_horizon_grid as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

PANELS = [
    {"name": "API p99", "values": [120, 125, 130, 240, 220], "sla_limit": 200, "breach_above": True, "unit": "ms"},
    {"name": "Uptime", "values": [99.98, 99.99, 99.96, 99.97, 99.99], "sla_limit": 99.9, "breach_above": False, "unit": "%"},
    {"name": "Error %", "values": [0.2, 0.3, 1.4, 0.3, 0.2], "sla_limit": 1.0, "breach_above": True, "unit": "%"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-horizon-grid"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_evaluate_sla_panels() -> None:
    ev = mod.evaluate_sla_panels(PANELS)["panels"]
    assert ev[0]["status"] == "breach"
    assert ev[1]["status"] == "ok"
    assert ev[2]["status"] == "warn"


def test_find_breached_panels() -> None:
    fb = mod.find_breached_panels(PANELS)
    assert fb["flagged_count"] == 2
    assert fb["panels"][0]["name"] == "API p99"


def test_summarize_exec_health() -> None:
    sh = mod.summarize_exec_health(PANELS)
    assert sh["ok_count"] == 1
    assert sh["warn_count"] == 1
    assert sh["breach_count"] == 1
    assert 50.0 <= sh["health_score"] <= 60.0


def test_export_panel_markdown() -> None:
    md = mod.export_panel_markdown(PANELS)
    assert "| API p99 |" in md["markdown"]


def test_render_spark_panel_svg_accessible() -> None:
    res = mod.render_spark_panel_svg(PANELS, title="Exec <SLA>", theme="dark")
    assert res["accessible"] is True
    assert res["breach_count"] == 1
    assert "&lt;SLA&gt;" in res["svg"]
    assert "<polyline" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_sla_panels", {"panels": []})["ok"] is False
    assert mod.handle_tool("evaluate_sla_panels", {"panels": [{"name": "X", "values": [1]}]})["ok"] is False
    assert mod.handle_tool("render_spark_panel_svg", {"panels": PANELS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"panels": PANELS})
    assert mod.main(["--tool", "summarize_exec_health", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["breach_count"] == 1
