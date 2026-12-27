"""Unit tests for agent-budget-sched plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_budgets,
    analyze_critical_path,
    handle_tool_call,
    plan_early_stop,
    simulate_preemption,
)
from src.agent_budget_sched import main


def _dag_tasks() -> list[dict]:
    return [
        {"id": "plan", "duration_ms": 200, "tokens": 1200, "min_tokens": 600, "priority": 8, "quality_value": 2.0},
        {"id": "retrieve", "duration_ms": 400, "deps": ["plan"], "tokens": 2000, "min_tokens": 1000, "priority": 9, "quality_value": 3.0},
        {"id": "style_check", "duration_ms": 150, "deps": ["plan"], "tokens": 800, "min_tokens": 400, "priority": 3, "optional": True, "quality_value": 1.0},
        {"id": "synth", "duration_ms": 300, "deps": ["retrieve", "style_check"], "tokens": 2500, "min_tokens": 1200, "priority": 10, "quality_value": 4.0},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-budget-sched"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_critical_path",
        "allocate_budgets",
        "simulate_preemption",
        "plan_early_stop",
    }


def test_analyze_critical_path_and_slack():
    res = analyze_critical_path(_dag_tasks())
    assert res["makespan_ms"] == 900
    assert res["critical_path"] == ["plan", "retrieve", "synth"]
    style = next(r for r in res["schedule"] if r["id"] == "style_check")
    assert style["slack_ms"] == 250
    assert style["on_critical_path"] is False


def test_analyze_critical_path_rejects_cycles():
    cyclic = [
        {"id": "a", "deps": ["b"]},
        {"id": "b", "deps": ["a"]},
    ]
    with pytest.raises(ValueError, match="cycle"):
        analyze_critical_path(cyclic)


def test_allocate_budgets_feasible_and_underfunded():
    res = allocate_budgets(_dag_tasks(), total_tokens=7000, total_latency_ms=1000, reserve_ratio=0.1)
    assert res["feasible"] is True
    assert res["reserve_tokens"] == 700
    assert res["allocated_tokens"] + res["reserve_tokens"] <= 7000
    assert res["within_latency_sla"] is True

    tight = allocate_budgets(_dag_tasks(), total_tokens=2000, total_latency_ms=500, reserve_ratio=0.1)
    assert tight["feasible"] is False
    assert any(a["underfunded"] for a in tight["allocations"])
    assert tight["within_latency_sla"] is False


def test_simulate_preemption_triggers_preempt():
    tasks = [
        {"id": "low", "duration_ms": 200, "priority": 1, "arrival_ms": 0},
        {"id": "urgent", "duration_ms": 100, "priority": 10, "arrival_ms": 50},
    ]
    res = simulate_preemption(tasks, max_concurrency=1, tick_ms=50, deadline_ms=350)
    assert res["total_preemptions"] >= 1
    assert res["preemptions_by_task"]["low"] >= 1
    assert res["sla_met"] is True
    assert res["task_windows"]["urgent"]["finish_ms"] == 150


def test_simulate_preemption_sla_miss():
    tasks = [{"id": "slow", "duration_ms": 400, "priority": 5}]
    res = simulate_preemption(tasks, max_concurrency=1, tick_ms=50, deadline_ms=200)
    assert res["sla_met"] is False
    assert "slow" in res["sla_misses"]


def test_plan_early_stop_skips_optional_and_degrades():
    res = plan_early_stop(_dag_tasks(), token_ceiling=3500, latency_ceiling_ms=1000, min_quality_floor=0.5)
    actions = {c["id"]: c["action"] for c in res["checkpoints"]}
    assert actions["plan"] == "execute"
    assert actions["retrieve"] == "execute"
    assert actions["style_check"] == "skip_optional"
    assert actions["synth"] == "degrade"
    assert res["first_stop_task"] == "synth"


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bogus", {})
    with pytest.raises(ValueError, match="unknown task"):
        analyze_critical_path([{"id": "a", "deps": ["missing"]}])
    res = handle_tool_call("analyze_critical_path", {"tasks": _dag_tasks()})
    assert res["makespan_ms"] == 900


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"tasks": _dag_tasks(), "total_tokens": 6000})
    assert main(["--tool", "allocate_budgets", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["feasible"] is True
