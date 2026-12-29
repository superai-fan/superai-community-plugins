"""Tests for svg-step-chart plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_step_chart as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

POINTS = [[0, 99.9], [2, 99.5], [4, 96.0], [6, 99.8], [10, 99.9]]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-step-chart"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_step_segments_modes() -> None:
    for m in ("after", "before", "mid"):
        res = mod.compute_step_segments(POINTS, mode=m)
        assert res["mode"] == m
        assert res["total_duration"] == 10.0


def test_detect_threshold_breaches() -> None:
    br = mod.detect_threshold_breaches(POINTS, threshold=99.0, breach_below=True)
    assert br["breach_count"] == 1
    assert br["total_breach_duration"] == 2.0
    assert br["availability_pct"] == 80.0


def test_summarize_state_durations() -> None:
    sm = mod.summarize_state_durations([[0, 1], [3, 0], [5, 1], [10, 1]])
    assert sm["transition_count"] == 2
    assert sm["states"][0]["value"] == 1.0


def test_export_step_markdown() -> None:
    md = mod.export_step_markdown(POINTS)
    assert "| State Value |" in md["markdown"]


def test_render_step_svg_accessible() -> None:
    res = mod.render_step_svg(POINTS, threshold=99.0, title="SLA <24h>", theme="dark")
    assert res["accessible"] is True
    assert res["availability_pct"] == 80.0
    assert "&lt;24h&gt;" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_step_segments", {"points": [[0, 1]]})["ok"] is False
    assert mod.handle_tool("compute_step_segments", {"points": POINTS, "mode": "bad"})["ok"] is False
    assert mod.handle_tool("render_step_svg", {"points": POINTS, "theme": "chalk"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"points": POINTS, "threshold": 99.0})
    assert mod.main(["--tool", "detect_threshold_breaches", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["availability_pct"] == 80.0
