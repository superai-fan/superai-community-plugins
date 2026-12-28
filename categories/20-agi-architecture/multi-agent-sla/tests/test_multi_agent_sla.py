"""Unit tests for multi-agent-sla plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_turn_budget,
    estimate_rework_impact,
    handle_tool_call,
    recommend_worker_count,
    simulate_swarm,
)
from src.multi_agent_sla import main


def _tasks() -> list[float]:
    return [30, 30, 25, 25, 20, 20, 15, 15]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-multi-agent-sla"
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_swarm",
        "recommend_worker_count",
        "estimate_rework_impact",
        "build_turn_budget",
    }


def test_simulate_swarm_speedup_and_sla():
    s1 = simulate_swarm(_tasks(), workers=1, rework_rate=0.0, sla_seconds=100)
    s4 = simulate_swarm(_tasks(), workers=4, rework_rate=0.0, sla_seconds=100)
    assert s1["sla_met"] is False
    assert s4["sla_met"] is True
    assert s4["wall_clock_s"] < s1["wall_clock_s"]
    assert s4["speedup_vs_serial"] > 2.0


def test_simulate_swarm_rework_adds_tokens():
    clean = simulate_swarm(_tasks(), workers=4, rework_rate=0.0)
    rework = simulate_swarm(_tasks(), workers=4, rework_rate=0.25)
    assert rework["estimated_tokens"] > clean["estimated_tokens"]
    assert rework["wall_clock_s"] > clean["wall_clock_s"]


def test_recommend_worker_count():
    rec = recommend_worker_count(_tasks(), sla_seconds=80, max_workers=8)
    assert rec["achievable"] is True
    assert rec["recommended_workers"] <= 4


def test_estimate_rework_impact():
    res = estimate_rework_impact(10, base_tokens_per_task=1000, rework_rates=[0.0, 0.5])
    assert res["scenarios"][0]["expected_multiplier"] == 1.0
    assert res["scenarios"][1]["expected_multiplier"] == 2.0
    assert res["scenarios"][1]["expected_tokens"] == 20000


def test_build_turn_budget():
    b = build_turn_budget(total_turns=40, total_tokens=100000, worker_count=4)
    assert b["allocations"]["per_worker"]["tokens"] > 0
    total = (
        b["allocations"]["coordinator"]["tokens"]
        + b["allocations"]["verifier"]["tokens"]
        + b["allocations"]["workers_pool"]["tokens"]
    )
    assert total == 100000


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="at least 1"):
        simulate_swarm([10], workers=0)
    res = handle_tool_call("build_turn_budget", {"total_turns": 20, "total_tokens": 50000})
    assert res["worker_count"] == 4


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"tasks": [10, 10, 10], "workers": 3})
    assert main(["--tool", "simulate_swarm", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["workers"] == 3
