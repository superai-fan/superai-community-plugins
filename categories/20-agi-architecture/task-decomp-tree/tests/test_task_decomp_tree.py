"""Tests for task-decomp-tree plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import task_decomp_tree as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-task-decomp-tree"
    assert manifest["slug"] == "task-decomp-tree"
    assert manifest["category"] == "AGI 架构探索"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_build_tree_rollups_and_exports() -> None:
    res = mod.handle_tool("build_task_tree", {
        "goal": "Launch Agent",
        "direction": "LR",
        "tasks": [
            {"id": "G1", "title": "Core Build", "effort_hours": 0},
            {"id": "T1", "title": "Design", "parent_id": "G1", "effort_hours": 2},
            {"id": "T2", "title": "Implement", "parent_id": "G1", "depends_on": ["T1"], "effort_hours": 5},
            {"id": "T3", "title": "Docs", "parent_id": "G1", "depends_on": ["T1"], "effort_hours": 1},
            {"id": "T4", "title": "Release", "parent_id": "G1", "depends_on": ["T2", "T3"], "effort_hours": 1},
        ],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["valid"] is True
    assert out["effort_rollups"]["G1"] == 9.0
    assert out["critical_path"]["project_duration_hours"] == 8.0
    assert out["critical_path"]["critical_path"] == ["T1", "T2", "T4"]
    assert "flowchart LR" in out["mermaid_graph"]
    assert "# Launch Agent" in out["markdown_outline"]


def test_detects_orphans_and_missing_deps() -> None:
    res = mod.handle_tool("build_task_tree", {
        "tasks": [
            {"id": "A", "title": "Orphan", "parent_id": "NOPE", "depends_on": ["GHOST"], "effort_hours": 2},
        ]
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["valid"] is False
    assert out["orphans"] == [{"id": "A", "missing_parent": "NOPE"}]
    assert out["missing_dependencies"] == [{"id": "A", "missing_dependency": "GHOST"}]


def test_detects_dependency_cycle() -> None:
    res = mod.handle_tool("build_task_tree", {
        "tasks": [
            {"id": "A", "title": "Step A", "depends_on": ["B"], "effort_hours": 1},
            {"id": "B", "title": "Step B", "depends_on": ["A"], "effort_hours": 1},
        ]
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["valid"] is False
    assert len(out["dependency_cycles"]) >= 1
    assert out["critical_path"]["acyclic"] is False


def test_compute_critical_path_slack() -> None:
    res = mod.handle_tool("compute_critical_path", {
        "tasks": [
            {"id": "A", "title": "A", "effort_hours": 3},
            {"id": "B", "title": "B", "effort_hours": 1},
            {"id": "C", "title": "C", "depends_on": ["A", "B"], "effort_hours": 2},
        ]
    })
    assert res["ok"] is True
    sched = res["result"]["schedule"]
    assert sched["A"]["slack"] == 0.0
    assert sched["B"]["slack"] == 2.0
    assert sched["C"]["ef"] == 5.0


def test_error_handling_and_export_tool() -> None:
    assert mod.handle_tool("bad_tool", {})["ok"] is False
    assert mod.handle_tool("build_task_tree", {"tasks": []})["ok"] is False
    assert mod.handle_tool("build_task_tree", {"tasks": [{"id": "A", "title": "x", "effort_hours": -1}]})["ok"] is False
    exp = mod.handle_tool("export_tree_diagrams", {"goal": "Demo", "tasks": [{"id": "A", "title": "One"}]})
    assert exp["ok"] is True
    assert "flowchart TD" in exp["result"]["mermaid_graph"]


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool", "compute_critical_path",
        "--args", json.dumps({"tasks": [{"id": "T1", "title": "Only", "effort_hours": 4}]}),
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["project_duration_hours"] == 4.0
