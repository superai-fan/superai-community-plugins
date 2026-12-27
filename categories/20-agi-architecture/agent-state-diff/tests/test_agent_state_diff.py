"""Unit tests for agent-state-diff plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_invariants,
    diff_states,
    find_divergence,
    handle_tool_call,
    rewind_and_patch,
)
from src.agent_state_diff import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-state-diff"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_states",
        "find_divergence",
        "check_invariants",
        "rewind_and_patch",
    }


def test_diff_states_nested_and_ignore():
    before = {"step": 1, "ts": 100, "mem": ["a"], "meta": {"mode": "fast", "old": True}}
    after = {"step": 2, "ts": 200, "mem": ["a", "b"], "meta": {"mode": "exact", "new": 1}}
    res = diff_states(before, after, ignore_paths=["ts"])
    assert res["identical"] is False
    paths = {c["path"] for c in res["changes"]}
    assert "$.ts" not in paths
    assert "$.step" in paths
    assert "$.mem[1]" in paths
    assert "$.meta.old" in paths
    assert "$.meta.new" in paths


def test_diff_states_type_changed():
    res = diff_states({"x": "1"}, {"x": 1})
    assert res["counts"]["type_changed"] == 1


def test_find_divergence_locates_first_step():
    run_a = [{"state": {"s": 0, "ts": 1}}, {"state": {"s": 1, "ts": 2}}, {"state": {"s": 2, "ts": 3}}]
    run_b = [{"state": {"s": 0, "ts": 9}}, {"state": {"s": 9, "ts": 8}}, {"state": {"s": 2, "ts": 7}}]
    res = find_divergence(run_a, run_b, ignore_paths=["ts"])
    assert res["diverged"] is True
    assert res["divergence_index"] == 1
    same = find_divergence(run_a, run_b, ignore_paths=["ts", "s"])
    assert same["diverged"] is False


def test_check_invariants_detects_violations():
    cps = [
        {"state": {"tokens": 100, "notes": ["a"], "mode": "safe"}},
        {"state": {"tokens": 250, "notes": ["a", "b", "c"], "mode": "safe"}},
        {"state": {"tokens": 200, "notes": ["a"], "mode": "unsafe"}},
    ]
    invs = [
        {"field": "tokens", "rule": "monotonic_non_decreasing"},
        {"field": "notes", "rule": "max_len", "value": 2},
        {"field": "mode", "rule": "eq", "value": "safe"},
    ]
    res = check_invariants(cps, invs)
    assert res["all_satisfied"] is False
    rules = {v["rule"] for v in res["violations"]}
    assert "monotonic_non_decreasing" in rules
    assert "max_len" in rules
    assert "eq" in rules


def test_rewind_and_patch():
    cps = [{"state": {"step": 0, "items": ["x"], "tmp": 1}}, {"state": {"step": 1, "items": ["x", "y"]}}]
    fork = rewind_and_patch(cps, target_index=0, patch={"items": {"$op": "append", "value": "z"}, "tmp": {"$op": "delete"}, "branch": True})
    assert fork["branched_state"] == {"step": 0, "items": ["x", "z"], "branch": True}
    assert fork["base_hash"] != fork["branched_hash"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="out of range"):
        rewind_and_patch([{"state": {}}], target_index=5, patch={})
    res = handle_tool_call("diff_states", {"before": {"a": 1}, "after": {"a": 1}})
    assert res["identical"] is True


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"before": {"a": 1}, "after": {"a": 2}})
    assert main(["--tool", "diff_states", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["change_count"] == 1
