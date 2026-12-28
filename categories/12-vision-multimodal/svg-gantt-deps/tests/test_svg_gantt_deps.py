"""Tests for svg-gantt-deps plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_gantt_deps as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

TASKS = [
    {"id": "T1", "name": "Spec", "duration": 3},
    {"id": "T2", "name": "Core", "duration": 6, "depends_on": ["T1"]},
    {"id": "T3", "name": "Docs", "duration": 2, "depends_on": ["T1"]},
    {"id": "T4", "name": "Ship", "duration": 1, "depends_on": ["T2", "T3"]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-gantt-deps"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_cpm_schedule() -> None:
    res = mod.compute_cpm_schedule(TASKS)
    assert res["makespan"] == 10.0
    assert res["critical_path"] == ["T1", "T2", "T4"]
    t3 = [n for n in res["nodes"] if n["id"] == "T3"][0]
    assert t3["slack"] == 4.0 and t3["critical"] is False


def test_detect_cycle_and_orphans() -> None:
    ok = mod.detect_cycle_and_orphans(TASKS)
    assert ok["valid_dag"] is True
    cyc = mod.detect_cycle_and_orphans([
        {"id": "A1", "duration": 1, "depends_on": ["B1"]},
        {"id": "B1", "duration": 1, "depends_on": ["A1"]},
    ])
    assert cyc["has_cycle"] is True and cyc["valid_dag"] is False


def test_simulate_task_delay() -> None:
    res = mod.simulate_task_delay(TASKS, "T3", 6.0)
    assert res["baseline_makespan"] == 10.0
    assert res["new_makespan"] == 12.0
    assert "T3" in res["newly_critical"]


def test_export_cpm_markdown() -> None:
    md = mod.export_cpm_markdown(TASKS)
    assert "| T2 | Core | 6 |" in md["markdown"]


def test_render_pert_svg_accessible() -> None:
    res = mod.render_pert_svg(TASKS, title="Launch <CPM>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;CPM&gt;" in res["svg"]
    assert "<marker" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_cpm_schedule", {"tasks": []})["ok"] is False
    assert mod.handle_tool("simulate_task_delay", {"tasks": TASKS, "task_id": "NOPE", "delay": 1})["ok"] is False
    assert mod.handle_tool("render_pert_svg", {"tasks": TASKS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"tasks": TASKS})
    assert mod.main(["--tool", "compute_cpm_schedule", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["makespan"] == 10.0
