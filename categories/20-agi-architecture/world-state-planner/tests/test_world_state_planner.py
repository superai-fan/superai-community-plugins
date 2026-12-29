"""Unit tests for world-state-planner plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    plan_actions,
    render_plan_mermaid,
    replan_diff,
    validate_plan,
)
from src.world_state_planner import main


def _release_actions() -> list[dict]:
    return [
        {"name": "fetch_source", "cost": 1, "pre": {}, "eff": {"has_source": True}},
        {"name": "build_fast", "cost": 5, "pre": {"has_source": True}, "eff": {"built": True}},
        {"name": "install_cache", "cost": 1, "pre": {"has_source": True}, "eff": {"has_cache": True}},
        {"name": "build_cached", "cost": 1, "pre": {"has_source": True, "has_cache": True}, "eff": {"built": True}},
        {"name": "run_tests", "cost": 2, "pre": {"built": True}, "eff": {"tested": True}},
        {"name": "publish", "cost": 1, "pre": {"built": True, "tested": True}, "eff": {"published": True}, "delete": ["dirty"]},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-world-state-planner"
    assert {t["name"] for t in TOOL_SPEC} == {
        "plan_actions",
        "replan_diff",
        "validate_plan",
        "render_plan_mermaid",
    }


def test_plan_actions_astar_finds_lowest_cost():
    res = plan_actions(
        initial_state={"dirty": True},
        goal={"published": True, "dirty": None},
        actions=_release_actions(),
        algorithm="astar",
    )
    assert res["found"] is True
    assert res["total_cost"] == 6.0
    assert res["plan"] == ["fetch_source", "install_cache", "build_cached", "run_tests", "publish"]
    assert "dirty" not in res["final_state"]


def test_plan_actions_bfs_finds_fewest_steps():
    res = plan_actions(
        initial_state={},
        goal={"published": True},
        actions=_release_actions(),
        algorithm="bfs",
    )
    assert res["found"] is True
    assert len(res["plan"]) == 4
    assert res["plan"][1] == "build_fast"


def test_plan_actions_already_satisfied_and_unreachable():
    done = plan_actions({"published": True}, {"published": True}, _release_actions())
    assert done["found"] is True
    assert done["plan"] == []
    assert done["total_cost"] == 0.0

    imposs = plan_actions({}, {"flying_pig": True}, _release_actions())
    assert imposs["found"] is False
    assert imposs["reason"] == "goal_unreachable"


def test_replan_diff_tracks_dropped_and_inserted():
    old_plan = ["fetch_source", "build_fast", "run_tests", "publish"]
    diff = replan_diff(
        previous_plan=old_plan,
        new_state={"has_source": True, "built": True},
        goal={"published": True},
        actions=_release_actions(),
    )
    assert diff["replanned_found"] is True
    assert diff["new_plan"] == ["run_tests", "publish"]
    assert "fetch_source" in diff["dropped_actions"]
    assert diff["cost_delta"] < 0


def test_validate_plan_success_and_failures():
    ok = validate_plan({}, {"published": True}, _release_actions(), ["fetch_source", "build_fast", "run_tests", "publish"])
    assert ok["valid"] is True
    assert ok["goal_met"] is True

    bad_pre = validate_plan({}, {"published": True}, _release_actions(), ["publish"])
    assert bad_pre["valid"] is False
    assert bad_pre["failed_step"] == 1
    assert "built" in bad_pre["missing_preconditions"]

    bad_goal = validate_plan({}, {"published": True}, _release_actions(), ["fetch_source"])
    assert bad_goal["valid"] is False
    assert bad_goal["goal_met"] is False


def test_render_plan_mermaid():
    res = plan_actions({}, {"published": True}, _release_actions())
    rendered = render_plan_mermaid(res, direction="TD")
    assert rendered["mermaid"].startswith("flowchart TD")
    assert "fetch_source" in rendered["mermaid"]
    assert rendered["step_count"] == len(res["plan"])


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="duplicate action"):
        plan_actions({}, {}, [{"name": "a"}, {"name": "a"}])
    res = handle_tool_call("plan_actions", {"initial_state": {}, "goal": {"has_source": True}, "actions": _release_actions()})
    assert res["plan"] == ["fetch_source"]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"initial_state": {}, "goal": {"has_source": True}, "actions": _release_actions()})
    assert main(["--tool", "plan_actions", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["found"] is True
