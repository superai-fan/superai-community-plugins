"""Tests for timeline-gantt-svg plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import timeline_gantt_svg as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SAMPLE_TASKS = [
    {"id": "t1", "name": "Spec", "group": "Core", "start": "2026-03-01", "end": "2026-03-05", "progress": 100},
    {"id": "t2", "name": "Build", "group": "Core", "start": "2026-03-06", "end": "2026-03-14", "depends_on": ["t1"], "progress": 60},
    {"id": "m1", "name": "Launch", "group": "Release", "start": "2026-03-15", "milestone": True, "depends_on": ["t2"]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-timeline-gantt-svg"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_schedule_clean_and_conflicts() -> None:
    good = mod.validate_schedule(SAMPLE_TASKS)
    assert good["valid"] is True and good["issues"] == []

    bad_tasks = [
        {"id": "a", "name": "A", "group": "G", "start": "2026-03-01", "end": "2026-03-10"},
        {"id": "b", "name": "B", "group": "G", "start": "2026-03-05", "end": "2026-03-12", "depends_on": ["a", "missing"]},
    ]
    bad = mod.validate_schedule(bad_tasks)
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "dependency_violation" in codes
    assert "missing_dependency" in codes
    assert "group_overlap" in codes


def test_compute_summary() -> None:
    s = mod.compute_summary(SAMPLE_TASKS)
    assert s["task_count"] == 3
    assert s["start"] == "2026-03-01" and s["end"] == "2026-03-15"
    assert s["milestone_count"] == 1
    assert 60 < s["weighted_progress"] < 90


def test_render_gantt_svg_light_and_dark() -> None:
    res = mod.render_gantt_svg(SAMPLE_TASKS, title="Release <v1>", today="2026-03-10", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "Today" in res["svg"]
    assert "<polygon" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])

    light = mod.render_gantt_svg(SAMPLE_TASKS, theme="light")
    ET.fromstring(light["svg"])


def test_shift_schedule() -> None:
    res = mod.shift_schedule(SAMPLE_TASKS, delta_days=5)
    assert res["tasks"][0]["start"] == "2026-03-06"
    assert res["validation"]["valid"] is True

    partial = mod.shift_schedule(SAMPLE_TASKS, delta_days=5, task_ids=["t1"])
    assert partial["validation"]["valid"] is False


def test_export_schedule_csv() -> None:
    res = mod.export_schedule_csv(SAMPLE_TASKS)
    assert res["row_count"] == 3
    assert "id,name,group,start,end" in res["csv"]
    assert "Launch" in res["csv"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_schedule", {"tasks": []})["ok"] is False
    assert mod.handle_tool("validate_schedule", {"tasks": [{"id": "x", "start": "2026-03-10", "end": "2026-03-01"}]})["ok"] is False
    assert mod.handle_tool("render_gantt_svg", {"tasks": SAMPLE_TASKS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"tasks": SAMPLE_TASKS})
    assert mod.main(["--tool", "compute_summary", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["span_days"] == 15
