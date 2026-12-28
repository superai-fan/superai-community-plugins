"""Tests for svg-gantt-compare plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_gantt_compare as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

TASKS = [
    {"id": "T1", "name": "Design", "plan_start": 0, "plan_end": 5, "actual_start": 0, "actual_end": 6},
    {"id": "T2", "name": "Build", "plan_start": 5, "plan_end": 12, "actual_start": 6, "actual_end": 14, "depends_on": ["T1"]},
    {"id": "T3", "name": "Docs", "plan_start": 5, "plan_end": 9, "actual_start": 5, "actual_end": 8, "depends_on": ["T1"]},
    {"id": "M1", "name": "Launch", "plan_start": 12, "plan_end": 12, "actual_start": 14, "actual_end": 14, "milestone": True, "depends_on": ["T2"]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-gantt-compare"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_schedule_variance_iso() -> None:
    iso = [{"id": "A", "name": "Alpha", "plan_start": "2026-01-01", "plan_end": "2026-01-05", "actual_start": "2026-01-01", "actual_end": "2026-01-07"}]
    res = mod.compute_schedule_variance(iso)
    assert res["uses_dates"] is True
    assert res["tasks"][0]["finish_slip"] == 2.0
    assert res["tasks"][0]["status"] == "slipped"


def test_detect_critical_slip() -> None:
    cp = mod.detect_critical_slip(TASKS)
    assert cp["critical_path"] == ["T1", "T2", "M1"]
    assert cp["cumulative_positive_slip"] == 5.0


def test_summarize_schedule_health() -> None:
    h = mod.summarize_schedule_health(TASKS)
    assert h["slipped_count"] == 3
    assert h["ahead_count"] == 1
    assert h["max_finish_slip"] == 2.0


def test_export_variance_markdown() -> None:
    md = mod.export_variance_markdown(TASKS)
    assert "| Build |" in md["markdown"]
    assert "| yes |" in md["markdown"]


def test_render_gantt_compare_svg_accessible() -> None:
    res = mod.render_gantt_compare_svg(TASKS, title="Release <v3>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v3&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_schedule_variance", {"tasks": []})["ok"] is False
    bad = [{"id": "A", "plan_start": 5, "plan_end": 2}]
    assert mod.handle_tool("compute_schedule_variance", {"tasks": bad})["ok"] is False
    assert mod.handle_tool("render_gantt_compare_svg", {"tasks": TASKS, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"tasks": TASKS})
    assert mod.main(["--tool", "detect_critical_slip", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["critical_count"] == 3
