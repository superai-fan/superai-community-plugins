"""Tests for matrix-job-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import matrix_job_planner as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-matrix-job-planner"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_expand_matrix_include_and_exclude() -> None:
    res = mod.expand_matrix(
        matrix={"os": ["linux", "macos"], "py": ["3.11", "3.12"]},
        exclude=[{"os": "macos", "py": "3.11"}],
        include=[
            {"os": "linux", "py": "3.12", "experimental": False},
            {"os": "windows", "py": "3.12", "duration_sec": 90},
        ],
    )
    assert res["cartesian_count"] == 4
    assert res["excluded_count"] == 1
    assert res["augmented_count"] == 1
    assert res["appended_count"] == 1
    assert res["job_count"] == 4
    aug = [j for j in res["jobs"] if j["vars"]["os"] == "linux" and j["vars"]["py"] == "3.12"][0]
    assert aug["vars"]["experimental"] is False


def test_pack_shards_lpt_balance() -> None:
    jobs = [
        {"id": "j1", "duration_sec": 100},
        {"id": "j2", "duration_sec": 60},
        {"id": "j3", "duration_sec": 50},
        {"id": "j4", "duration_sec": 40},
        {"id": "j5", "duration_sec": 30},
    ]
    res = mod.pack_shards(jobs, shard_count=2)
    assert res["effective_shards"] == 2
    assert res["makespan_sec"] == 140.0
    assert res["skew_sec"] == 0.0
    assert res["balance_ratio"] == 1.0


def test_pack_shards_caps_at_job_count() -> None:
    jobs = [{"id": "a", "duration_sec": 10}, {"id": "b", "duration_sec": 20}]
    res = mod.pack_shards(jobs, shard_count=5)
    assert res["effective_shards"] == 2


def test_build_wave_dag_and_critical_path() -> None:
    jobs = [
        {"id": "lint", "duration_sec": 20},
        {"id": "build", "duration_sec": 50},
        {"id": "test_a", "duration_sec": 40, "needs": ["build"]},
        {"id": "test_b", "duration_sec": 70, "needs": ["build"]},
        {"id": "deploy", "duration_sec": 15, "needs": ["lint", "test_a", "test_b"]},
    ]
    dag = mod.build_wave_dag(jobs)
    assert dag["wave_count"] == 3
    assert dag["waves"][0]["job_ids"] == ["build", "lint"]
    assert dag["waves"][1]["job_ids"] == ["test_a", "test_b"]
    assert dag["waves"][2]["job_ids"] == ["deploy"]
    assert dag["critical_path_sec"] == 135.0


def test_build_wave_dag_cycle_and_missing_dep() -> None:
    cyc = [
        {"id": "a", "duration_sec": 10, "needs": ["b"]},
        {"id": "b", "duration_sec": 10, "needs": ["a"]},
    ]
    assert mod.handle_tool("build_wave_dag", {"jobs": cyc})["ok"] is False
    miss = [{"id": "a", "duration_sec": 10, "needs": ["ghost"]}]
    assert mod.handle_tool("build_wave_dag", {"jobs": miss})["ok"] is False


def test_simulate_execution_max_parallel_and_pass() -> None:
    jobs = [
        {"id": "a", "duration_sec": 30},
        {"id": "b", "duration_sec": 30},
        {"id": "c", "duration_sec": 30},
    ]
    res = mod.simulate_execution(jobs, max_parallel=2, fail_fast=False)
    assert res["overall_status"] == "passed"
    assert res["makespan_sec"] == 60.0
    assert res["runner_seconds"] == 90.0
    assert res["counts"]["passed"] == 3


def test_simulate_execution_fail_fast_cancels_inflight_and_pending() -> None:
    jobs = [
        {"id": "fast_fail", "duration_sec": 10, "outcome": "fail"},
        {"id": "slow_ok", "duration_sec": 100, "outcome": "pass"},
        {"id": "queued", "duration_sec": 20, "outcome": "pass"},
    ]
    res = mod.simulate_execution(jobs, max_parallel=2, fail_fast=True)
    assert res["overall_status"] == "failed"
    assert res["counts"]["failed"] == 1
    assert res["counts"]["cancelled"] == 2
    assert res["makespan_sec"] == 10.0


def test_optimize_matrix_plan_cost_and_speedup() -> None:
    plan = mod.optimize_matrix_plan(
        matrix={"os": ["linux", "macos"], "suite": ["unit", "e2e"]},
        shard_count=2,
        max_parallel=2,
        cost_per_minute=0.01,
        duration_by_axis={"os": {"macos": 2.0}, "suite": {"e2e": 3.0}},
        default_duration_sec=60.0,
    )
    assert plan["job_count"] == 4
    assert plan["parallel_speedup"] > 1.0
    assert plan["estimated_cost"] > 0.0
    assert len(plan["shards"]) == 2


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"matrix": {"a": [1, 2], "b": ["x"]}})
    assert mod.main(["--tool", "expand_matrix", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["job_count"] == 2

    assert mod.main(["--tool", "expand_matrix", "--args", "{bad"]) == 2
