"""Tests for superai-dag-checkpoint-sim."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dag_checkpoint_sim as mod  # noqa: E402


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-dag-checkpoint-sim"
    assert manifest["slug"] == "dag-checkpoint-sim"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert manifest["homepage"] == "https://superai.fan/plugins/dag-checkpoint-sim"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_young_daly_formula() -> None:
    res = mod.handle_tool(
        "compute_young_daly",
        {"checkpoint_cost_sec": 120, "mtbf_sec": 14400, "recovery_cost_sec": 60},
    )
    assert res["ok"] is True
    data = res["result"]
    expected_young = math.sqrt(2.0 * 120.0 * 14400.0)
    assert abs(data["young_interval_sec"] - expected_young) < 0.05
    assert data["regime"] == "normal"
    assert 0.8 < data["optimal_efficiency_est"] < 1.0


def test_simulate_recovery_cost_analytical_and_replay() -> None:
    base = {
        "job_duration_sec": 3600,
        "checkpoint_interval_sec": 900,
        "checkpoint_cost_sec": 60,
        "mtbf_sec": 10000,
        "recovery_cost_sec": 30,
    }
    ana = mod.handle_tool("simulate_recovery_cost", base)
    assert ana["ok"] is True
    assert ana["result"]["mode"] == "analytical"
    assert ana["result"]["expected_wall_clock_sec"] > 3600

    rep = mod.handle_tool("simulate_recovery_cost", {**base, "failure_times_sec": [1200, 2600]})
    assert rep["ok"] is True
    data = rep["result"]
    assert data["mode"] == "replay"
    assert data["failure_count"] == 2
    assert data["replayed_wasted_recompute_sec"] == 1100.0
    assert data["replayed_recovery_sec"] == 60.0


def test_sweep_checkpoint_intervals_finds_minimum() -> None:
    res = mod.handle_tool(
        "sweep_checkpoint_intervals",
        {"job_duration_sec": 28800, "checkpoint_cost_sec": 120, "mtbf_sec": 14400},
    )
    assert res["ok"] is True
    data = res["result"]
    min_wall = min(row["expected_wall_clock_sec"] for row in data["curve"])
    assert data["best_wall_clock_sec"] == min_wall
    assert len(data["curve"]) >= 6


def test_place_dag_checkpoints_respects_budget() -> None:
    tasks = [
        {"id": "ingest", "duration_sec": 500, "deps": []},
        {"id": "clean", "duration_sec": 600, "deps": ["ingest"]},
        {"id": "train", "duration_sec": 900, "deps": ["clean"]},
        {"id": "eval", "duration_sec": 400, "deps": ["train"]},
        {"id": "publish", "duration_sec": 200, "deps": ["eval"]},
    ]
    res = mod.handle_tool(
        "place_dag_checkpoints",
        {"tasks": tasks, "mtbf_sec": 14400, "target_interval_sec": 800, "max_checkpoints": 1},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["task_count"] == 5
    assert data["checkpoint_count"] == 1
    assert data["placements"][0]["after_task"] == "clean"


def test_audit_checkpoint_policy_grades() -> None:
    good = mod.handle_tool(
        "audit_checkpoint_policy",
        {"policy": {"checkpoint_cost_sec": 120, "mtbf_sec": 14400, "checkpoint_interval_sec": 1800, "job_duration_sec": 7200}},
    )
    assert good["ok"] is True
    assert good["result"]["grade"] == "pass"

    bad = mod.handle_tool(
        "audit_checkpoint_policy",
        {"policy": {"checkpoint_cost_sec": 100, "mtbf_sec": 1000, "checkpoint_interval_sec": 2000, "job_duration_sec": 5000}},
    )
    assert bad["ok"] is True
    assert bad["result"]["grade"] in {"warn", "fail"}
    assert bad["result"]["finding_count"] >= 1


def test_error_handling_and_cycle_rejection() -> None:
    assert mod.handle_tool("unknown")["ok"] is False
    assert mod.handle_tool("compute_young_daly", {"checkpoint_cost_sec": -1, "mtbf_sec": 100})["ok"] is False
    cyclic = [
        {"id": "a", "duration_sec": 10, "deps": ["b"]},
        {"id": "b", "duration_sec": 10, "deps": ["a"]},
    ]
    assert mod.handle_tool("place_dag_checkpoints", {"tasks": cyclic, "mtbf_sec": 1000})["ok"] is False
    assert mod.handle_tool("sweep_checkpoint_intervals", {"job_duration_sec": 100, "checkpoint_cost_sec": 10, "mtbf_sec": 1000, "candidate_intervals_sec": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-dag-checkpoint-sim"
    assert len(listed["tools"]) == 5

    args_json = json.dumps({"checkpoint_cost_sec": 60, "mtbf_sec": 3600})
    assert mod.main(["--tool", "compute_young_daly", "--args", args_json]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert mod.main(["--tool", "compute_young_daly", "--args", "not-json"]) == 2
