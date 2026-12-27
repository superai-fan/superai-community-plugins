"""Tests for chart-pareto-svg plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_pareto_svg as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ITEMS = {"Timeout": 50, "Auth": 32, "Parse": 10, "Disk": 5, "Other": 3}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-pareto-svg"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_pareto_table() -> None:
    t = mod.compute_pareto_table(ITEMS, threshold_pct=80.0)
    assert t["total"] == 100.0
    assert t["vital_count"] == 2
    assert t["rows"][0]["label"] == "Timeout"
    assert t["rows"][1]["cumulative_pct"] == 82.0


def test_find_vital_few() -> None:
    vf = mod.find_vital_few(ITEMS, threshold_pct=80.0)
    assert vf["vital_labels"] == ["Timeout", "Auth"]
    assert vf["trivial_count"] == 3


def test_compare_pareto_snapshots() -> None:
    curr = {"Timeout": 20, "Auth": 18, "Parse": 10, "Disk": 5, "Other": 3}
    diff = mod.compare_pareto_snapshots(ITEMS, curr)
    assert diff["total_delta"] == -44.0
    assert diff["changes"][0]["label"] == "Timeout"


def test_export_pareto_markdown() -> None:
    md = mod.export_pareto_markdown(ITEMS)
    assert "| 1 | Timeout |" in md["markdown"]


def test_render_pareto_svg_accessible() -> None:
    res = mod.render_pareto_svg(ITEMS, title="Incidents <Q4>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Q4&gt;" in res["svg"]
    assert "<polyline" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_pareto_table", {"items": {}})["ok"] is False
    assert mod.handle_tool("compute_pareto_table", {"items": {"A": 0, "B": 0}})["ok"] is False
    assert mod.handle_tool("render_pareto_svg", {"items": ITEMS, "theme": "invalid"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"items": ITEMS})
    assert mod.main(["--tool", "find_vital_few", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["vital_count"] == 2
