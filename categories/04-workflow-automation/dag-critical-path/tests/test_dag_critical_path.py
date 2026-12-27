"""Tests for dag-critical-path plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dag_critical_path as mod


def _sample_dag() -> list[dict]:
    return [
        {"id": "A", "duration": 4, "crash_duration": 2, "crash_cost": 100},
        {"id": "B", "duration": 6, "depends_on": ["A"], "crash_duration": 3, "crash_cost": 120},
        {"id": "C", "duration": 3, "depends_on": ["A"]},
        {"id": "D", "duration": 2, "depends_on": ["B", "C"], "crash_duration": 1, "crash_cost": 200},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dag-critical-path"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_dag_valid_and_cycle() -> None:
    ok = mod.validate_dag(_sample_dag())
    assert ok["valid"] is True
    assert ok["task_count"] == 4

    cyc = mod.validate_dag([
        {"id": "x", "duration": 1, "depends_on": ["y"]},
        {"id": "y", "duration": 2, "depends_on": ["x"]},
    ])
    assert cyc["valid"] is False
    assert set(cyc["cycle_nodes"]) == {"x", "y"}


def test_compute_cpm_slack_and_critical_path() -> None:
    cpm = mod.compute_cpm(_sample_dag())
    assert cpm["project_duration"] == 12.0
    assert cpm["critical_path"] == ["A", "B", "D"]
    by_id = {s["id"]: s for s in cpm["schedule"]}
    assert by_id["C"]["total_slack"] == 3.0
    assert by_id["C"]["free_slack"] == 3.0
    assert by_id["B"]["is_critical"] is True


def test_compute_pert_expected_and_probability() -> None:
    tasks = [
        {"id": "p1", "optimistic": 2, "most_likely": 4, "pessimistic": 12},
        {"id": "p2", "optimistic": 1, "most_likely": 2, "pessimistic": 9, "depends_on": ["p1"]},
    ]
    res = mod.compute_pert(tasks, deadline=10.0)
    assert res["expected_duration"] == 8.0
    assert res["critical_path_variance"] > 0.0
    assert 0.5 < res["completion_probability"] < 1.0


def test_suggest_crashing_picks_cheapest_first() -> None:
    res = mod.suggest_crashing(_sample_dag(), target_duration=9.0)
    assert res["target_met"] is True
    assert res["total_saved"] == 3.0
    assert res["actions"][0]["task_id"] == "B"
    assert res["total_crash_cost"] == 120.0


def test_suggest_crashing_stops_when_no_crash_left() -> None:
    res = mod.suggest_crashing([{"id": "solo", "duration": 10}], target_duration=5)
    assert res["target_met"] is False
    assert res["final_duration"] == 10.0


def test_export_schedule_report_near_critical() -> None:
    tasks = [
        {"id": "start", "duration": 2},
        {"id": "main", "duration": 5, "depends_on": ["start"]},
        {"id": "side", "duration": 4.5, "depends_on": ["start"]},
    ]
    rep = mod.export_schedule_report(tasks, near_critical_slack=1.0)
    assert rep["near_critical_tasks"] == ["side"]
    assert rep["avg_parallelism"] > 1.0


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_cpm", {"tasks": [{"id": "a", "duration": 1, "depends_on": ["missing"]}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"tasks": _sample_dag()})
    assert mod.main(["--tool", "compute_cpm", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["project_duration"] == 12.0

    assert mod.main(["--tool", "compute_cpm", "--args", "{bad"]) == 2
