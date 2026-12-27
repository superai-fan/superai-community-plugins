"""Tests for superai-dag-cost-frontier."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dag_cost_frontier as mod  # noqa: E402


def _dag() -> list[dict]:
    return [
        {"id": "init", "duration_sec": 10},
        {"id": "s1", "duration_sec": 40, "deps": ["init"]},
        {"id": "s2", "duration_sec": 40, "deps": ["init"]},
        {"id": "s3", "duration_sec": 40, "deps": ["init"]},
        {"id": "s4", "duration_sec": 40, "deps": ["init"]},
        {"id": "merge", "duration_sec": 10, "deps": ["s1", "s2", "s3", "s4"]},
    ]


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
    assert manifest["id"] == "superai-dag-cost-frontier"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_simulate_dag_config_parallel_speedup() -> None:
    one = mod.handle_tool("simulate_dag_config", {"tasks": _dag(), "workers": 1})
    four = mod.handle_tool("simulate_dag_config", {"tasks": _dag(), "workers": 4})
    assert one["ok"] is True and four["ok"] is True
    assert one["result"]["makespan_sec"] == 180.0
    assert four["result"]["makespan_sec"] == 60.0
    assert four["result"]["total_cost"] > one["result"]["total_cost"]


def test_compute_pareto_frontier_drops_dominated() -> None:
    res = mod.handle_tool("compute_pareto_frontier", {"tasks": _dag(), "worker_counts": [1, 2, 4, 8]})
    assert res["ok"] is True
    data = res["result"]
    # 8 workers cannot beat 4 workers on makespan and costs more.
    frontier_workers = [p["workers"] for p in data["pareto_frontier"]]
    assert 8 not in frontier_workers
    assert 1 in frontier_workers and 4 in frontier_workers


def test_find_knee_point() -> None:
    res = mod.handle_tool("find_knee_point", {"tasks": _dag(), "worker_counts": [1, 2, 3, 4, 8], "startup_overhead_sec": 5})
    assert res["ok"] is True
    assert res["result"]["knee"]["workers"] in {2, 3, 4}


def test_select_within_constraints() -> None:
    res = mod.handle_tool(
        "select_within_constraints",
        {"tasks": _dag(), "worker_counts": [1, 2, 4], "max_makespan_sec": 100.0, "objective": "min_cost"},
    )
    assert res["ok"] is True
    assert res["result"]["feasible"] is True
    assert res["result"]["selected"]["workers"] == 2

    impossible = mod.handle_tool(
        "select_within_constraints",
        {"tasks": _dag(), "worker_counts": [1, 2], "max_makespan_sec": 20.0},
    )
    assert impossible["ok"] is True
    assert impossible["result"]["feasible"] is False


def test_compare_tier_profiles() -> None:
    profiles = [
        {"name": "small", "workers": 2, "worker_cost_per_sec": 0.01, "speedup_factor": 1.0},
        {"name": "fast", "workers": 4, "worker_cost_per_sec": 0.03, "speedup_factor": 2.0},
        {"name": "wasteful", "workers": 6, "worker_cost_per_sec": 0.05, "speedup_factor": 1.0},
    ]
    res = mod.handle_tool("compare_tier_profiles", {"tasks": _dag(), "profiles": profiles})
    assert res["ok"] is True
    frontier_names = {p["name"] for p in res["result"]["pareto_frontier"]}
    assert "wasteful" not in frontier_names


def test_error_handling_and_cycle() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("simulate_dag_config", {"tasks": _dag(), "workers": 0})["ok"] is False
    cyclic = [{"id": "a", "duration_sec": 5, "deps": ["b"]}, {"id": "b", "duration_sec": 5, "deps": ["a"]}]
    assert mod.handle_tool("simulate_dag_config", {"tasks": cyclic, "workers": 2})["ok"] is False
    assert mod.handle_tool("select_within_constraints", {"tasks": _dag(), "worker_counts": [1], "objective": "other"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-dag-cost-frontier"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"tasks": _dag(), "workers": 2})
    assert mod.main(["--tool", "simulate_dag_config", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "simulate_dag_config", "--args", "{bad"]) == 2
