"""Tests for workflow-dag-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import workflow_dag_diff as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-workflow-dag-diff"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_diff_dag_structure() -> None:
    v1 = [{"id": "a", "duration": 2}, {"id": "b", "duration": 3, "depends_on": ["a"]}]
    v2 = [{"id": "a", "duration": 4}, {"id": "c", "duration": 5, "depends_on": ["a"]}]
    diff = mod.diff_dag_structure(v1, v2)
    assert diff["added_steps"] == ["c"]
    assert diff["removed_steps"] == ["b"]
    assert diff["duration_changes"] == [{"id": "a", "before": 2.0, "after": 4.0, "delta": 2.0}]


def test_compare_critical_paths() -> None:
    v1 = [{"id": "build", "duration": 5}, {"id": "test", "duration": 4}]
    v2 = [{"id": "build", "duration": 5}, {"id": "test", "duration": 4, "depends_on": ["build"]}]
    cp = mod.compare_critical_paths(v1, v2)
    assert cp["v1_duration"] == 5.0
    assert cp["v2_duration"] == 9.0
    assert cp["duration_delta"] == 4.0


def test_detect_serialization_regressions() -> None:
    v1 = [{"id": "lint", "duration": 2}, {"id": "unit", "duration": 3}]
    v2 = [{"id": "lint", "duration": 2}, {"id": "unit", "duration": 3, "depends_on": ["lint"]}]
    ser = mod.detect_serialization_regressions(v1, v2)
    assert ser["has_regression"] is True
    assert ser["newly_serialized_pairs"] == [{"before": "lint", "after": "unit"}]


def test_check_backward_compat() -> None:
    v1 = [{"id": "a", "duration": 1}, {"id": "b", "duration": 1}]
    v2_break = [{"id": "a", "duration": 1}]
    assert mod.check_backward_compat(v1, v2_break)["verdict"] == "breaking"

    v2_safe = [{"id": "a", "duration": 1}, {"id": "b", "duration": 1}, {"id": "c", "duration": 1, "depends_on": ["b"]}]
    assert mod.check_backward_compat(v1, v2_safe)["verdict"] == "safe"


def test_emit_dag_diff_report() -> None:
    v1 = [{"id": "a", "duration": 2}]
    v2 = [{"id": "a", "duration": 2}, {"id": "b", "duration": 3, "depends_on": ["a"]}]
    rep = mod.emit_dag_diff_report(v1, v2)
    assert "# DAG Revision Diff Report" in rep["markdown"]
    assert rep["compatibility"]["compatible"] is True


def test_cycle_rejected() -> None:
    cyc = [{"id": "a", "depends_on": ["b"]}, {"id": "b", "depends_on": ["a"]}]
    assert mod.handle_tool("compare_critical_paths", {"v1_steps": cyc, "v2_steps": cyc})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"v1_steps": [{"id": "a", "duration": 2}], "v2_steps": [{"id": "a", "duration": 5}]})
    assert mod.main(["--tool", "compare_critical_paths", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "diff_dag_structure", "--args", "{bad"]) == 2
