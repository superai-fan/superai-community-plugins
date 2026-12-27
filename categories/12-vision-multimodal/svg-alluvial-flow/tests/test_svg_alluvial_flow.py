"""Tests for svg-alluvial-flow plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_alluvial_flow as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

STAGES = ["Source", "Trial", "Outcome"]
FLOWS = [
    {"path": ["Organic", "Active", "Paid"], "value": 55},
    {"path": ["Organic", "Idle", "Churned"], "value": 25},
    {"path": ["Ads", "Active", "Paid"], "value": 30},
    {"path": ["Ads", "Drop", "Churned"], "value": 40},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-alluvial-flow"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_build_alluvial_layout() -> None:
    lay = mod.build_alluvial_layout(STAGES, FLOWS)
    assert lay["stage_count"] == 3
    assert lay["total_flow"] == 150.0
    for col in lay["columns"]:
        assert sum(n["value"] for n in col) == 150.0


def test_compute_dropoff_metrics() -> None:
    dm = mod.compute_dropoff_metrics(STAGES, FLOWS)
    assert dm["end_retention_pct"] == round(85 / 150 * 100, 2)
    assert dm["top_leak"] is not None
    assert dm["top_leak"]["source"] == "Ads"


def test_trace_cohort_paths() -> None:
    tr = mod.trace_cohort_paths(STAGES, FLOWS, top_k=2)
    assert len(tr["paths"]) == 2
    assert tr["paths"][0]["value"] == 55.0


def test_export_alluvial_markdown() -> None:
    md = mod.export_alluvial_markdown(STAGES, FLOWS, top_k=3)
    assert "| Organic -> Active -> Paid |" in md["markdown"]


def test_render_alluvial_svg_accessible() -> None:
    res = mod.render_alluvial_svg(STAGES, FLOWS, title="Journey <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<path" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_alluvial_layout", {"stages": ["Only"], "flows": FLOWS})["ok"] is False
    assert mod.handle_tool("build_alluvial_layout", {"stages": STAGES, "flows": [{"path": ["A", "B"], "value": 5}]})["ok"] is False
    assert mod.handle_tool("render_alluvial_svg", {"stages": STAGES, "flows": FLOWS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"stages": STAGES, "flows": FLOWS})
    assert mod.main(["--tool", "compute_dropoff_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total_flow"] == 150.0
