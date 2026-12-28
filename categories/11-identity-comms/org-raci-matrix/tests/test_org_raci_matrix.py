"""Tests for org-raci-matrix plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import org_raci_matrix as mod


def _sample_matrix() -> tuple[list[str], list[dict]]:
    roles = ["PM", "Backend", "Frontend", "QA"]
    tasks = [
        {"id": "T1", "name": "Define Spec", "assignments": {"PM": "AR", "Backend": "C", "Frontend": "C", "QA": "I"}},
        {"id": "T2", "name": "Build API", "assignments": {"PM": "I", "Backend": "AR", "Frontend": "C", "QA": "I"}},
        {"id": "T3", "name": "Build UI", "assignments": {"PM": "I", "Backend": "C", "Frontend": "AR", "QA": "I"}},
        {"id": "T4", "name": "Release QA", "assignments": {"PM": "I", "Backend": "C", "Frontend": "C", "QA": "AR"}},
    ]
    return roles, tasks


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-org-raci-matrix"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_clean_matrix() -> None:
    roles, tasks = _sample_matrix()
    res = mod.validate_matrix(roles, tasks)
    assert res["verdict"] == "pass"
    assert res["valid_tasks"] == 4
    assert res["orphan_tasks"] == []
    assert res["unused_roles"] == []
    assert res["health_score"] == 100


def test_validate_flags_invariants_and_invalid_codes() -> None:
    roles = ["Lead", "Dev", "Unused"]
    tasks = [
        {"id": "T1", "name": "No A", "assignments": {"Dev": "R"}},
        {"id": "T2", "name": "Dual A", "assignments": {"Lead": "A", "Dev": "AR"}},
        {"id": "T3", "name": "No R", "assignments": {"Lead": "A", "Dev": "C"}},
        {"id": "T4", "name": "Orphan", "assignments": {}},
        {"id": "T5", "name": "Bad", "assignments": {"Lead": "AX", "Dev": "R"}},
    ]
    res = mod.validate_matrix(roles, tasks)
    codes = {i["code"] for i in res["issues"]}
    assert res["verdict"] == "fail"
    assert "MISSING_ACCOUNTABLE" in codes
    assert "MULTIPLE_ACCOUNTABLE" in codes
    assert "MISSING_RESPONSIBLE" in codes
    assert "ORPHAN_TASK" in codes
    assert "INVALID_CODE" in codes
    assert "UNUSED_ROLE" in codes


def test_analyze_workload_bottleneck_and_spof() -> None:
    roles = ["Owner", "Helper1", "Helper2"]
    tasks = [
        {"id": "T1", "name": "Core 1", "weight": 2.0, "assignments": {"Owner": "AR", "Helper1": "I"}},
        {"id": "T2", "name": "Core 2", "assignments": {"Owner": "AR", "Helper2": "I"}},
        {"id": "T3", "name": "Core 3", "assignments": {"Owner": "AR"}},
    ]
    res = mod.analyze_workload(roles, tasks)
    assert "Owner" in res["bottlenecks"]
    assert len(res["single_point_of_failure_tasks"]) == 3
    assert res["summary"]["imbalance_cv"] > 0.5


def test_diff_matrices_detects_changes_and_a_transfer() -> None:
    roles, tasks = _sample_matrix()
    base = {"roles": roles, "tasks": tasks}
    target = {
        "roles": ["PM", "Backend", "Frontend", "QA", "Security"],
        "tasks": [
            {"id": "T1", "name": "Define Spec", "assignments": {"PM": "A", "Backend": "R", "Frontend": "C", "QA": "I"}},
            {"id": "T2", "name": "Build API", "assignments": {"PM": "A", "Backend": "R", "Frontend": "C", "QA": "I", "Security": "C"}},
            {"id": "T5", "name": "Pen Test", "assignments": {"Security": "AR"}},
        ],
    }
    diff = mod.diff_matrices(base, target)
    assert diff["added_roles"] == ["Security"]
    assert "T5" in diff["added_tasks"]
    assert set(diff["removed_tasks"]) == {"T3", "T4"}
    assert any(t["task_id"] == "T2" and t["from_a"] == ["Backend"] and t["to_a"] == ["PM"] for t in diff["accountability_transfers"])


def test_suggest_rebalancing_fixes_gaps_and_overload() -> None:
    roles = ["Busy", "Free"]
    tasks = [
        {"id": "T1", "name": "A", "assignments": {"Busy": "AR"}},
        {"id": "T2", "name": "B", "assignments": {"Busy": "AR"}},
        {"id": "T3", "name": "C", "assignments": {"Busy": "AR"}},
        {"id": "T4", "name": "D", "assignments": {"Busy": "R"}},
    ]
    sug = mod.suggest_rebalancing(roles, tasks, max_a_per_role=2, max_r_per_role=2)
    actions = [s["action"] for s in sug["suggestions"]]
    assert "assign_a" in actions
    assert "reassign_r" in actions
    assert sug["projected_imbalance_cv"]["after"] < sug["projected_imbalance_cv"]["before"]


def test_export_markdown_and_csv() -> None:
    roles, tasks = _sample_matrix()
    md = mod.export_matrix(roles, tasks, fmt="markdown", include_summary=True)
    assert md["row_count"] == 4
    assert "| ID | Task | PM | Backend | Frontend | QA |" in md["content"]
    assert "Total A" in md["content"]

    csv_out = mod.export_matrix(roles, tasks, fmt="csv", include_summary=False)
    assert "ID,Task,PM,Backend,Frontend,QA" in csv_out["content"]
    assert "Total A" not in csv_out["content"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_matrix", {"roles": [], "tasks": []})["ok"] is False
    assert mod.handle_tool("export_matrix", {"roles": ["PM"], "tasks": [], "fmt": "xml"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"roles": ["PM", "Eng"], "tasks": [{"id": "T1", "name": "Ship", "assignments": {"PM": "A", "Eng": "R"}}]})
    assert mod.main(["--tool", "validate_matrix", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "pass"
