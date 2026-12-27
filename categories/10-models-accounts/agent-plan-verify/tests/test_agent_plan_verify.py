"""Tests for superai-agent-plan-verify."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

VALID_PLAN = [
    {"id": "fetch", "preconditions": ["creds_ok"], "effects": ["data_loaded"], "tokens": 500, "cost_usd": 0.01, "duration_ms": 200},
    {"id": "transform", "depends_on": ["fetch"], "preconditions": ["data_loaded"], "effects": ["artifact_ok"], "tokens": 800, "cost_usd": 0.02, "duration_ms": 300},
    {"id": "publish", "depends_on": ["transform"], "preconditions": ["artifact_ok"], "effects": ["live"], "side_effect": True, "rollback": "unpublish", "tokens": 400, "cost_usd": 0.01, "duration_ms": 150},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-agent-plan-verify"
    assert manifest["slug"] == "agent-plan-verify"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-plan-verify"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_verify_plan_dag_valid_and_invalid() -> None:
    ok = handle_tool("verify_plan_dag", {"tasks": VALID_PLAN, "goals": ["live"]})
    assert ok["ok"] is True
    assert ok["result"]["valid"] is True
    assert ok["result"]["execution_order"] == ["fetch", "transform", "publish"]

    bad = handle_tool(
        "verify_plan_dag",
        {"tasks": [{"id": "a", "depends_on": ["b", "ghost"]}, {"id": "b", "depends_on": ["a"]}], "goals": ["done"]},
    )
    assert bad["ok"] is True
    assert bad["result"]["valid"] is False
    assert len(bad["result"]["cyclic_tasks"]) == 2
    assert bad["result"]["missing_dependencies"] == ["a->ghost"]
    assert bad["result"]["uncovered_goals"] == ["done"]


def test_simulate_plan_state_success_and_blocked() -> None:
    ok = handle_tool("simulate_plan_state", {"tasks": VALID_PLAN, "initial_facts": ["creds_ok"], "goals": ["live"]})
    assert ok["ok"] is True
    assert ok["result"]["all_steps_executable"] is True
    assert ok["result"]["goals_satisfied"] is True

    blocked = handle_tool("simulate_plan_state", {"tasks": VALID_PLAN, "initial_facts": [], "goals": ["live"]})
    assert blocked["ok"] is True
    assert blocked["result"]["all_steps_executable"] is False
    assert blocked["result"]["goals_satisfied"] is False


def test_audit_rollback_coverage() -> None:
    safe = handle_tool("audit_rollback_coverage", {"tasks": VALID_PLAN})
    assert safe["ok"] is True and safe["result"]["safe"] is True

    unsafe = handle_tool(
        "audit_rollback_coverage",
        {"tasks": [{"id": "delete_old", "side_effect": True}, {"id": "noop", "side_effect": False}]},
    )
    assert unsafe["ok"] is True and unsafe["result"]["safe"] is False
    assert unsafe["result"]["missing_rollback_tasks"] == ["delete_old"]


def test_check_plan_budget_parallel_critical_path() -> None:
    tasks = [
        {"id": "p1", "duration_ms": 200, "cost_usd": 0.02, "tokens": 500},
        {"id": "p2", "duration_ms": 400, "cost_usd": 0.03, "tokens": 600},
        {"id": "join", "depends_on": ["p1", "p2"], "duration_ms": 100, "cost_usd": 0.01, "tokens": 200},
    ]
    res = handle_tool("check_plan_budget", {"tasks": tasks, "max_cost_usd": 0.1, "max_tokens": 1500, "max_duration_ms": 550})
    assert res["ok"] is True
    assert res["result"]["within_budget"] is True
    assert res["result"]["sequential_duration_ms"] == 700.0
    assert res["result"]["critical_path_duration_ms"] == 500.0


def test_negative_effect_removes_fact() -> None:
    tasks = [
        {"id": "lock", "preconditions": ["free"], "effects": ["locked"], "neg_effects": ["free"]},
        {"id": "step2", "depends_on": ["lock"], "preconditions": ["free"], "effects": ["done"]},
    ]
    res = handle_tool("simulate_plan_state", {"tasks": tasks, "initial_facts": ["free"], "goals": ["done"]})
    assert res["ok"] is True
    assert res["result"]["goals_satisfied"] is False


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("verify_plan_dag", {"tasks": []})["ok"] is False
    assert handle_tool("verify_plan_dag", {"tasks": [{"id": "dup"}, {"id": "dup"}]})["ok"] is False
    assert handle_tool("simulate_plan_state", {"tasks": [{"id": "a", "depends_on": ["a"]}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "verify_plan_dag", "--args", json.dumps({"tasks": VALID_PLAN, "goals": ["live"]})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
    assert main(["--tool", "verify_plan_dag", "--args", "{bad"]) == 1
