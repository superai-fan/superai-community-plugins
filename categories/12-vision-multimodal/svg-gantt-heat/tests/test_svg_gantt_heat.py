"""Tests for svg-gantt-heat plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_gantt_heat as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

PERIODS = ["W1", "W2", "W3"]
TEAMS = [
    {"name": "Platform", "capacity": 40, "alloc": [32, 48, 36]},
    {"name": "Design", "capacity": 30, "alloc": [18, 20, 34]},
    {"name": "QA", "capacity": 25, "alloc": [12, 15, 18]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-gantt-heat"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_utilization_matrix() -> None:
    mat = mod.compute_utilization_matrix(PERIODS, TEAMS)
    assert mat["team_count"] == 3
    assert mat["total_capacity"] == 95.0
    assert mat["rows"][0]["cells"][1]["overallocated"] is True


def test_find_overallocations() -> None:
    ov = mod.find_overallocations(PERIODS, TEAMS)
    assert ov["overallocation_count"] == 2
    assert ov["peak_alert"]["team"] == "Platform"


def test_suggest_load_rebalance() -> None:
    rb = mod.suggest_load_rebalance(PERIODS, TEAMS)
    assert rb["suggestion_count"] >= 2
    assert any(s["from_team"] == "Platform" and s["shift_units"] == 8.0 for s in rb["suggestions"])


def test_export_utilization_markdown() -> None:
    md = mod.export_utilization_markdown(PERIODS, TEAMS)
    assert "| Platform | 40 |" in md["markdown"]


def test_render_resource_heat_svg_accessible() -> None:
    res = mod.render_resource_heat_svg(PERIODS, TEAMS, title="Load <Q2>", theme="dark")
    assert res["accessible"] is True
    assert res["overallocation_count"] == 2
    assert "&lt;Q2&gt;" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_utilization_matrix", {"periods": [], "teams": TEAMS})["ok"] is False
    bad = [{"name": "Zero", "capacity": 0, "alloc": [1, 2, 3]}]
    assert mod.handle_tool("compute_utilization_matrix", {"periods": PERIODS, "teams": bad})["ok"] is False
    assert mod.handle_tool("render_resource_heat_svg", {"periods": PERIODS, "teams": TEAMS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"periods": PERIODS, "teams": TEAMS})
    assert mod.main(["--tool", "find_overallocations", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["overallocation_count"] == 2
